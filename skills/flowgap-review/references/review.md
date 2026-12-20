# Review guide

Each key under `groups` is a cluster ID. Use short, descriptive titles such as “Delivery date change”. The report displays all reviewer text. Use an approved organization name or a neutral label. Keep `summary` to the main recommendation and one measured fact. Record the method, threshold, review scope and limitations in `context`. Use `note` for a risk the queue may miss, such as uncommon requests mixed into booking calls.

| state | When to use it | Fields to complete |
|---|---|---|
| review | Missing evidence or conflicting samples | title, evidence if available |
| covered | An existing route supports the request | title, evidence naming the route |
| split | Several caller goals share the group | title, evidence, change explaining how to separate them |
| test | Evidence supports a specific routing change or handoff test | title, evidence, owner role, change, check |

Write `check` as a pass condition covering the normal path and a fallback. For example, a delivery reschedule test passes when the system offers only available dates and preserves the original slot if the lookup fails. Use proposed roles when no owner is assigned. Do not assume a tool exists without checking the flow.

Count transfer signals only within flagged groups. A zero count does not prove that requests were resolved. Report how many calls were ungrouped when available. Distinguish group-level findings from call-level counts. Do not extrapolate savings or claim accuracy without independent labels.

Example decisions for the bundled synthetic dataset are in [decisions.json](../assets/decisions.json). Reuse the structure only. Every new analysis needs its own worksheet.
