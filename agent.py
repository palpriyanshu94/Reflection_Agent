#!/usr/bin/env python3
"""
agent.py — Reflection Tree Walker

Loads the tree from reflection-tree.json and walks it deterministically.
- No LLM calls at runtime
- No randomness — same answers always produce same conversation
- Accumulates axis signals and interpolates reflection text
- Produces a summary at the end

Usage:
    python agent.py
    python agent.py --tree path/to/custom-tree.json
    python agent.py --transcript  # run silently, just show transcript at end
"""

import json
import sys
import os
import argparse
import textwrap
from pathlib import Path
from typing import Optional


# ── Guardrails ────────────────────────────────────────────────────────────────
# These validate the tree on load so we fail fast rather than silently
# producing wrong output (anti-hallucination for static data)

REQUIRED_NODE_FIELDS = {"id", "parentId", "type", "text", "options", "target", "signal"}
VALID_NODE_TYPES = {"start", "question", "decision", "reflection", "bridge", "summary", "end"}

def validate_tree(tree: dict) -> list[str]:
    """Return a list of validation errors. Empty list = tree is valid."""
    errors = []
    nodes = {n["id"]: n for n in tree.get("nodes", [])}

    if not nodes:
        errors.append("Tree has no nodes.")
        return errors

    if "START" not in nodes:
        errors.append("Tree must have a node with id='START'.")

    for node in tree["nodes"]:
        nid = node.get("id", "<missing id>")

        # All required fields present
        missing = REQUIRED_NODE_FIELDS - set(node.keys())
        if missing:
            errors.append(f"Node '{nid}' missing fields: {missing}")

        # Valid type
        if node.get("type") not in VALID_NODE_TYPES:
            errors.append(f"Node '{nid}' has unknown type: {node.get('type')}")

        # parentId references must exist (null is allowed)
        pid = node.get("parentId")
        if pid and pid not in nodes:
            errors.append(f"Node '{nid}' has parentId='{pid}' which does not exist.")

        # target references must exist (null is allowed)
        tgt = node.get("target")
        if tgt and tgt not in nodes:
            errors.append(f"Node '{nid}' has target='{tgt}' which does not exist.")

        # question nodes must have at least 2 options
        if node.get("type") == "question" and len(node.get("options", [])) < 2:
            errors.append(f"Question node '{nid}' must have at least 2 options.")

    return errors


# ── State ─────────────────────────────────────────────────────────────────────

class SessionState:
    def __init__(self):
        self.answers: dict[str, str] = {}        # nodeId -> answer text
        self.signals: dict[str, int] = {          # signal key -> tally
            "axis1:internal": 0, "axis1:external": 0,
            "axis2:contribution": 0, "axis2:entitlement": 0,
            "axis3:self": 0, "axis3:altro": 0,
        }
        self.path: list[str] = []                 # ordered list of node ids visited
        self.transcript: list[dict] = []          # for export

    def record_signal(self, signal: Optional[str]):
        if signal and signal in self.signals:
            self.signals[signal] += 1

    def record_answer(self, node_id: str, answer: str):
        self.answers[node_id] = answer

    def dominant(self, axis: str) -> str:
        """Return 'internal'/'external', 'contribution'/'entitlement', or 'self'/'altro'."""
        pairs = {
            "axis1": ("internal", "external"),
            "axis2": ("contribution", "entitlement"),
            "axis3": ("altro", "self"),
        }
        if axis not in pairs:
            return "unknown"
        a, b = pairs[axis]
        return a if self.signals.get(f"{axis}:{a}", 0) >= self.signals.get(f"{axis}:{b}", 0) else b

    def dominant_label(self, axis: str) -> str:
        d = self.dominant(axis)
        labels = {
            "internal":     "you saw your choices in what happened",
            "external":     "the day felt like it was happening to you",
            "contribution": "you focused on what you gave",
            "entitlement":  "you were tracking what you were owed",
            "altro":        "others were in the frame with you",
            "self":         "you were mostly in your own frame",
        }
        return labels.get(d, d)

    def interpolate(self, text: str) -> str:
        """Replace {NODE_ID.answer} and {axis*.dominant/dominant_label} placeholders."""
        if not text:
            return text

        import re

        # Replace {NODE_ID.answer}
        def replace_answer(m):
            node_id = m.group(1)
            return self.answers.get(node_id, f"[{node_id}]")

        text = re.sub(r"\{([A-Z0-9_]+)\.answer\}", replace_answer, text)

        # Replace axis signals
        for axis in ("axis1", "axis2", "axis3"):
            text = text.replace(f"{{{axis}.dominant}}", self.dominant(axis))
            text = text.replace(f"{{{axis}.dominant_label}}", self.dominant_label(axis))

        return text


# ── Routing ───────────────────────────────────────────────────────────────────

def resolve_decision(node: dict, state: SessionState) -> Optional[str]:
    """
    Parse decision node options and return the next node id.
    Format: "answer=OPT1|OPT2:TARGET_ID;answer=OPT3:TARGET_ID2"
    """
    raw_options = node.get("options", [])
    # options can be a list of strings or a single string
    if isinstance(raw_options, list):
        rules_str = ";".join(raw_options)
    else:
        rules_str = raw_options

    # Find the most recent answered question (the immediate parent in the path)
    parent_id = node.get("parentId")
    last_answer = state.answers.get(parent_id, "")

    for rule in rules_str.split(";"):
        rule = rule.strip()
        if not rule:
            continue
        if not rule.startswith("answer="):
            continue
        rest = rule[len("answer="):]
        if ":" not in rest:
            continue
        opts_part, target = rest.rsplit(":", 1)
        accepted = [o.strip() for o in opts_part.split("|")]
        if last_answer in accepted:
            return target.strip()

    return None


def find_children(node_id: str, nodes: dict) -> list[dict]:
    """Return all nodes whose parentId matches node_id."""
    return [n for n in nodes.values() if n.get("parentId") == node_id]


def next_node(current: dict, state: SessionState, nodes: dict) -> Optional[dict]:
    """Determine the next node after the current one."""
    ntype = current.get("type")

    # Explicit target overrides everything
    tgt = current.get("target")
    if tgt:
        return nodes.get(tgt)

    # Decision nodes: parse routing rules
    if ntype == "decision":
        target_id = resolve_decision(current, state)
        if target_id:
            return nodes.get(target_id)
        return None

    # For other types: find child node
    children = find_children(current["id"], nodes)
    if len(children) == 1:
        return children[0]
    if len(children) > 1:
        # Among multiple children, prefer decision nodes first
        decision_children = [c for c in children if c["type"] == "decision"]
        if decision_children:
            return decision_children[0]
        return children[0]

    return None


# ── Rendering ─────────────────────────────────────────────────────────────────

WIDTH = 64

def hr(char="─"):
    print(char * WIDTH)

def wrap_print(text: str, indent: int = 2):
    prefix = " " * indent
    for line in text.split("\n"):
        if line.strip():
            for wrapped in textwrap.wrap(line, WIDTH - indent):
                print(prefix + wrapped)
        else:
            print()

def render_question(node: dict, state: SessionState) -> str:
    """Display question and return the selected answer."""
    print()
    hr()
    wrap_print(state.interpolate(node["text"]))
    print()
    options = node["options"]
    for i, opt in enumerate(options, 1):
        print(f"  [{i}] {opt}")
    print()

    while True:
        try:
            raw = input("  Your choice (enter number): ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n\n  Session ended early.\n")
            sys.exit(0)

        if raw.isdigit():
            idx = int(raw) - 1
            if 0 <= idx < len(options):
                chosen = options[idx]
                print(f"\n  ✓ {chosen}")
                return chosen
        print(f"  Please enter a number between 1 and {len(options)}.")


def render_reflection(node: dict, state: SessionState):
    print()
    hr("═")
    print("  REFLECTION")
    hr("═")
    wrap_print(state.interpolate(node["text"]))
    print()
    input("  (Press Enter to continue...)")


def render_bridge(node: dict, state: SessionState):
    print()
    hr("·")
    wrap_print(state.interpolate(node["text"]))
    hr("·")


def render_summary(node: dict, state: SessionState, tree: dict):
    # Build summary_reflection from template
    key = f"{state.dominant('axis1')}_{state.dominant('axis2')}_{state.dominant('axis3')}"
    templates = tree.get("summary_templates", {})
    summary_reflection = templates.get(key, "A full day. The fact that you're here, reflecting, means something.")

    # Inject into state so interpolation works
    state.answers["summary_reflection"] = summary_reflection

    print()
    hr("═")
    print("  TODAY'S REFLECTION SUMMARY")
    hr("═")
    wrap_print(state.interpolate(node["text"]))
    print()
    hr("═")


def render_start(node: dict, state: SessionState):
    print()
    print("═" * WIDTH)
    title = "  Daily Reflection"
    print(title)
    print("═" * WIDTH)
    wrap_print(state.interpolate(node["text"]))


def render_end(node: dict, state: SessionState):
    print()
    hr()
    wrap_print(state.interpolate(node["text"]))
    hr()
    print()


# ── Main walk loop ─────────────────────────────────────────────────────────────

def walk(tree: dict):
    nodes = {n["id"]: n for n in tree["nodes"]}
    state = SessionState()
    current = nodes["START"]

    while current:
        nid = current["id"]
        ntype = current["type"]
        state.path.append(nid)

        # Record signal
        state.record_signal(current.get("signal"))

        # Render based on type
        if ntype == "start":
            render_start(current, state)
            nxt = next_node(current, state, nodes)

        elif ntype == "question":
            answer = render_question(current, state)
            state.record_answer(nid, answer)
            state.transcript.append({"node": nid, "type": "question",
                                      "text": current["text"], "answer": answer})
            nxt = next_node(current, state, nodes)

        elif ntype == "decision":
            # Invisible to user — just route
            nxt = next_node(current, state, nodes)
            if nxt is None:
                # Guardrail: decision couldn't route — warn and end
                print(f"\n  [Warning] Decision node '{nid}' could not route. Check tree data.")
                break

        elif ntype == "reflection":
            render_reflection(current, state)
            state.transcript.append({"node": nid, "type": "reflection",
                                      "text": state.interpolate(current["text"])})
            nxt = next_node(current, state, nodes)

        elif ntype == "bridge":
            render_bridge(current, state)
            nxt = next_node(current, state, nodes)

        elif ntype == "summary":
            render_summary(current, state, tree)
            state.transcript.append({"node": nid, "type": "summary",
                                      "text": state.interpolate(current["text"])})
            nxt = next_node(current, state, nodes)

        elif ntype == "end":
            render_end(current, state)
            break

        else:
            print(f"  [Unknown node type: {ntype}]")
            nxt = next_node(current, state, nodes)

        # Guardrail: cycle detection
        if nxt and nxt["id"] in state.path:
            print(f"\n  [Warning] Cycle detected at node '{nxt['id']}'. Stopping.")
            break

        current = nxt

    return state


# ── Entry point ───────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Daily Reflection Tree Walker")
    parser.add_argument("--tree", type=str, default=None,
                        help="Path to tree JSON file (default: reflection-tree.json next to this script)")
    args = parser.parse_args()

    tree_path = args.tree or (Path(__file__).parent / "reflection-tree.json")
    if not Path(tree_path).exists():
        print(f"\n  ERROR: Tree file not found: {tree_path}\n")
        sys.exit(1)

    with open(tree_path, "r", encoding="utf-8") as f:
        try:
            tree = json.load(f)
        except json.JSONDecodeError as e:
            print(f"\n  ERROR: Invalid JSON in tree file: {e}\n")
            sys.exit(1)

    # Validate tree before running — guardrail against malformed data
    errors = validate_tree(tree)
    if errors:
        print("\n  Tree validation failed:")
        for err in errors:
            print(f"    - {err}")
        print()
        sys.exit(1)

    walk(tree)


if __name__ == "__main__":
    main()
