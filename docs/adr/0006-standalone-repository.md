# ADR 0006 — Ship as a standalone repository, coursework kept separate

- Status: Accepted
- Date: 2026-12-15

## Context
FacadeLab grew out of a CMU 15-112 term project. That coursework lives in a
separate, already-version-controlled location alongside logs, AI prompt notes,
citations, Rhino/Grasshopper files and licensed weather data — none of which
belong in a public open-source release. Academic-integrity and data-licensing
concerns require a clean separation.

## Decision
Publish FacadeLab from its **own** repository containing only the application,
package, tests, docs and infrastructure. The original coursework is **not**
copied in and its repository is **not** modified. A `.gitignore` excludes
coursework logs, AI prompt notes, citations, CAD binaries and all weather
datasets. Attribution to the coursework origin and to AI-assisted development is
given in the README, CHANGELOG and this ADR set, without importing any
coursement artefacts.

## Consequences
- The public repo is clean, legally shareable and understandable to newcomers.
- Provenance is preserved through documentation rather than file copying.
- The coursework remains intact and private in its original location.
