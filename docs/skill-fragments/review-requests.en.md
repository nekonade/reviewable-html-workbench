## Position comments and AI-defined choice reviews

Reviewers can click body text or a gap between paragraphs without selecting text, then attach a comment to that insertion position. Use this for boundary feedback such as “insert a line break here” or “add a figure between these paragraphs”; no model declaration is needed.

Only when the user should answer a bounded decision, add `review_requests` to the target block. Define the question and options for that specific review instead of reusing a fixed approve/reject pair. Each request ID must be unique across the document, option IDs must be unique within the request, `target.text` must exactly match visible text, and repeated target text must be disambiguated with `prefix` / `suffix`. Use `single` for exactly one selection or `multiple` for one or more selections. Do not add a request for ordinary free-form feedback; reviewers can also switch a matched request back to a regular comment.

Choice answers snapshot the original question, options, and selected IDs in `choice_response`. After `ingest-review`, read `choice_response.selected_options` IDs and labels in addition to `comment`; apply resolved choices from `check-gates.resolved_actionable`. Published HTML must not retain position markers, choice controls, or `review_requests` metadata.
