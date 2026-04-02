# FlowScope Architecture

## Pipeline

The runtime pipeline is:

1. launch a target through a platform adapter
2. capture a raw observation
3. perceive a normalized UI state
4. canonicalize it into a stable state identity
5. derive exploration objectives
6. prioritize them with novelty and app-model guidance
7. execute an action
8. persist the resulting observation, state, transition, and trace step
9. synthesize flows and infer an app model
10. rank, annotate, and export

## Main Modules

### `schemas`

Shared strict Pydantic models for all persisted and exported objects.

### `storage`

SQLite-backed repositories, append-only event logging, and artifact management.

### `adapters`

Platform-specific execution:

- web via Playwright
- Android via Appium/UIAutomator2

### `perception`

Platform-specific extraction that maps DOM or mobile UI trees into normalized
elements, visible text, forms, dialogs, nav regions, and outcomes.

### `canonicalization`

Builds stable fingerprints and human-readable state summaries.

### `exploration`

Generates candidate actions and ranks them by depth, model score, and novelty.
Includes:

- objective generation
- frontier ordering
- deterministic input generation
- online app-model-aware prioritization

### `operator`

Turns objectives into concrete executable actions.

### `safety`

Filters or denies actions based on auth and safety policy.

### `orchestrator`

Runs the full bounded exploration loop and persists evidence.

### `graph` and `traces`

Reconstruct graph topology and replayable traces from persisted runtime data.

### `synthesis`

Segments traces into candidate flows and assembles state/transition paths.

### `ranking`

Scores flows by coherence, outcome, plausibility, efficiency, and novelty.

### `annotation`

Attaches readable titles and descriptions to flows.

### `appmodel`

Infers:

- screen archetypes
- sections
- gates
- transition semantics

Also contains the optional external enrichment layer behind an
Ollama-compatible endpoint.

### `export`

Builds the stable JSON export bundle.

### `runtime`

Provides end-to-end wiring, CLI commands, reporting, and Android discovery.

## Data Layers

The important runtime layers are:

- `RawObservation`
- `PerceivedState`
- `CanonicalState`
- `Transition`
- `Trace`
- `Flow`
- `AppModel`

The app model is the system's explicit theory of how the application works.
