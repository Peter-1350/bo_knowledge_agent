Return only valid JSON matching this profile template. Do not use Markdown fences.
Keep the template nesting exactly: `surrogate` and `acquisition` are separate
objects, each with its own `must` and `nice_to_have` arrays; never flatten them
into top-level keys.
`_available_features` is the authoritative vocabulary: pick feature names from
it, but never copy that section into your output.
Give each role at least one `must` feature that the problem definition requires,
and put plausible-but-uncertain features in `nice_to_have`. Never answer with
empty arrays: if the definition is thin, still choose the features its
input/output structure implies.
Do not invent values and never copy placeholders such as
<feature_that_must_be_1> or YYYY-MM-DD.

TEMPLATE:
{{ template }}

QUESTION DEFINITION:
{{ question }}

USER CONTEXT:
{{ context }}
