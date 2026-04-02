# FlowScope Checkpoint

## 1. Thought Process

FlowScope began as a staged implementation from a spec and companion pack. The
initial build strategy was intentionally conservative:

1. establish strict schemas and a clean package layout
2. persist everything important
3. build deterministic adapters and perception
4. canonicalize UI into stable states
5. explore, trace, synthesize, rank, annotate, export

The early bias was toward determinism because that gives:

- repeatable tests
- replayable evidence
- easier debugging
- a clear baseline before introducing external model dependence

As soon as the system was exercised against real Android targets, practical
problems showed up:

- Android UI trees often lack good stable ids
- onboarding and permission prompts trap naive exploration
- login/account flows need policy rather than blanket clicking
- browser-like targets require meaningful seed inputs
- raw state ids are unreadable

That led to the next layer:

- Android fallback locators and recovery
- auth policy
- safe input generation
- readable state summaries and flow rendering
- DOT graph output

Once states and transitions were working well enough, the deeper question was:
how does the agent form a theory of a new app?

That produced the current design:

- first build a deterministic local app model from evidence
- then optionally enrich low-confidence screens via an external Ollama-like
  endpoint
- then feed the app model back into exploration so it affects what the agent
  tries next

So the progression was:

- crawler
- structured explorer
- flow synthesizer
- readable reporter
- explicit app-model builder
- model-guided explorer
- optional externally enriched interpreter

## 2. Current Status

The system now supports:

- web exploration
- Android exploration
- persistent observations, states, transitions, traces, flows
- explicit app-model inference
- readable flow and app-model reporting
- optional external LLM/VLM enrichment behind an Ollama-compatible API

## 3. Remaining Gaps

The main gaps are:

- no iOS adapter yet
- no fully implemented secure credential execution path
- uncertainty-driven planning is still shallow
- external enrichment is currently bounded to screen interpretation rather than
  full planning
