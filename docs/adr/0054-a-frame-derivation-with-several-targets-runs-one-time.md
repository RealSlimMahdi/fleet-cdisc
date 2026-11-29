# A frame derivation with several targets runs one time

A frame `@derivation` can declare several targets, for example
`@derivation(targets=["SAFFL", "ITTFL"])`. `to_spec_yaml()` wrote the same
`callable:` on each target. `from_spec` ran the function for SAFFL, then
stopped on ITTFL with "would overwrite the existing column". With
`overwrite=True`, the function ran a second time on its own result. A function
that also converts WEIGHT from lb to kg then divided it two times, and
`fleet run --overwrite` wrote a wrong WEIGHT with no message (LIN-F02,
QC-REPORT question Q5).

## The decision

- **`callable:` on the first target, `from_callable: <first target>` on the
  others.** `to_spec_yaml()` writes the first target, in frame order, with
  `callable:`. Each other target of the same function gets
  `algorithm: derivation` and `from_callable: SAFFL`.
- **The function runs one time per `from_spec`.** A `from_callable:` block
  does not call the function. It checks that an earlier block derived the
  named variable with `callable:`, and that the frame holds the target. The
  overwrite guard does not apply to it.
- **An older file still runs correctly.** When a block gives the `callable:`
  of a frame derivation that already ran in this `from_spec`, Fleet reads it
  as `from_callable:` of the first target.
- **Define-XML gives each target its own MethodDef.** The `from_callable:`
  target takes the text and the FormalExpression of the callable.

## Considered options

- **No new key: run each frame callable one time, by the callable name only.**
  Rejected: the file then gives no sign that ITTFL comes from the SAFFL block,
  and a reviewer who reads ITTFL alone expects one more run.
- **A `targets:` list on the first block.** Rejected: ITTFL then has no
  `derivation:` of its own, and a variable with no derivation is a
  carry-through (ADR-0006).

## Consequences

- A study cannot run one frame function two times in one `from_spec` under
  one name. That use has no clinical reason.
- `from_spec(only=["ITTFL"])` on a `from_callable:` block stops: the callable
  block of SAFFL must run first.
