# Toyapp sessions

These are two real sessions of the toyapp (govtech-responsibleai/agentic-eval-toyapp), as
Langfuse returned them. `metis engine evaluate` saved them in the demo experiment
`demo-toyapp-workshop-lite-20261119-173824` under `apps/api`.

The tests of the check-eval-ready-observability skill use them as the baseline, and break one
row at a time. Keep them real: a made-up trace only tests what its author assumed Langfuse
returns.

Both sessions go through the toyapp's multi-agent path, so they fail T9 of the trace contract
until govtech-responsibleai/agentic-eval-toyapp#104 is fixed.
