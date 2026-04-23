# Design Write-Up — Daily Reflection Tree

## Why These Questions

The hardest design constraint was writing options that aren't leading. Most
reflection tools already have a "right answer" baked into how they phrase
things. An option like "I took ownership" signals virtue immediately — people
pick it because it sounds good, not because it's true. So I worked backwards:
what would someone actually think or say in each scenario, across the full
spectrum, without any option feeling like a trap?

The weather metaphor for the opening question ("Clear skies / Overcast / Stormy
/ Unpredictable") was a deliberate abstraction. Asking "how was your day?" gets
a rehearsed answer. Asking for a metaphor bypasses that — people respond more
honestly when the framing is slightly unfamiliar. It also sets a tone: this is
reflective, not evaluative.

For Axis 1 (Locus), I avoided the word "control" in the question options
entirely. Rotter's locus of control framework is well-known enough that naming
it would prime people toward socially desirable answers. Instead, the options
describe behaviors — "I changed my approach," "I waited to see if it resolved
itself" — which reveal locus without telegraphing which is "better."

For Axis 2 (Orientation), the entitlement options were the trickiest to write.
Entitlement is invisible to the person holding it (as the brief notes) — so
the options had to be honest without being accusatory. "Kept track of it — it
matters that it's noticed" is something a reasonable person might genuinely
think. It's not a character flaw framed as an answer; it's a real feeling
that opens a useful reflection.

For Axis 3 (Radius), I used a progression structure in the options themselves
(Mostly myself → My team → A specific colleague → The person at the end of the
chain) that mirrors Maslow's hierarchy from deficiency to transcendence. The
options aren't random — they're ordered by widening radius, which means the
question teaches even before the answer is given.

---

## How I Designed the Branching

The primary branch point for each axis is the opening question for that axis.
A single high/low routing at the start of each axis creates two main subtrees,
and then a second question deepens the nuance within that subtree before the
reflection node is reached.

This two-question-per-axis structure was a deliberate trade-off. A single
question per axis would be too blunt — one answer can't reliably surface a
psychological orientation. Three questions per axis would make the session feel
like a survey. Two questions creates just enough texture: the first question
routes broadly, the second question provides the specific detail the reflection
node interpolates back.

The key structural choice was separating routing (decision nodes) from signal
accumulation (signals on question nodes). This means the tree can route on
immediate answers while building a cumulative picture across turns. The summary
uses both — it routes to a template based on the dominant signal across all
three axes.

I chose not to make the axes affect each other's routing. Axis 2 doesn't branch
differently based on Axis 1 outcomes. This was intentional: the axes are meant
to be genuinely independent lenses. Cross-axis routing would create too many
paths (2³ = 8 at minimum) and the branching complexity would outweigh the
psychological benefit at this tree size.

---

## Psychological Sources

**Axis 1** is grounded in Julian Rotter's locus of control (1954) and Carol
Dweck's growth vs fixed mindset research (2006). The key insight from both is
that the framing people use to describe events — not the events themselves —
predicts future behavior. The reflection nodes for this axis don't push people
toward internal locus; they surface the reframe as a question ("somewhere in
there, you made a call — what was it?") rather than a declaration.

**Axis 2** draws on Campbell et al.'s work on psychological entitlement (2004)
and Organ's organizational citizenship behavior framework (1988). The design
challenge here was that entitlement is ego-syntonic — it doesn't feel like
entitlement from the inside. The questions are written to make the behavior
visible without naming it, because naming it defensively shuts down reflection.

**Axis 3** draws on Maslow's later work on self-transcendence (1969) and
Batson's research on perspective-taking (2011). The reflection nodes here are
the most careful in tone — transcendence is a direction, not a standard. Someone
who was entirely self-focused today gets a gentle push ("try picking one person
whose day might be different because of what you do") not a verdict.

The no-moralizing constraint shaped every reflection node. The test I applied:
would someone on the "less healthy" end of each axis feel seen rather than
judged after reading their reflection? If the reflection felt like a report
card, I rewrote it.

---

## Guardrails Against Hallucination

Since this tool runs with no LLM at runtime, hallucination in the traditional
sense isn't possible. But there's an analogous risk: the tree silently
misrouting due to malformed data, producing a reflection that doesn't match
the answers given. I treated this as the "hallucination problem" for a static
tree and built four guardrails into the agent:

1. **Tree validation on load** — the agent checks all node fields, types,
   parentId references, and target references before the session starts.
   If any are broken, it exits with a clear error rather than running.

2. **Decision node fallback warning** — if a decision node can't match any
   routing rule, the agent prints a warning and stops rather than silently
   picking a random branch.

3. **Cycle detection** — if a node id appears twice in the path, the agent
   stops and reports it.

4. **Interpolation safety** — if a placeholder like `{A1_OPEN.answer}` refers
   to a node that was never answered (e.g. due to a routing shortcut), the
   agent substitutes `[A1_OPEN]` rather than crashing or printing raw template
   syntax.

---

## What I'd Improve With More Time

**Finer-grained signal accumulation.** Currently, signals are binary per node
(present or absent). A more nuanced system would weight signals by the
question's position in the conversation — an early answer is less reliable than
a third-question confirmation of the same orientation.

**Axis interaction.** Right now the axes are fully independent. With more nodes,
I'd want to vary Axis 3 questions slightly based on Axis 1 outcome — someone
who showed strong internal locus gets asked about others differently than
someone who felt powerless. The psychology supports this: agency and perspective-
taking interact.

**The "mixed" path.** The current tree handles mixed signals (both internal and
external, contribution and entitlement) with a generic mixed reflection. A
better design would have specific nodes for the genuinely ambivalent person —
because that's a psychologically distinct state, not just an average.

**Cadence effects.** The tree is designed for a single session. With repeated
use, the most valuable data isn't today's dominant — it's the drift over time.
A persistence layer that tracks axis signals across sessions and surfaces trends
("You've been in external locus for three days in a row — what's the pattern?")
would be a meaningful extension.
