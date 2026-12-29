## Image write-in review and OCR

Right-clicking a registered image (under `assets/images/`) in the HTML shows "Copy & Review". Clicking it copies the image to `annotations/image-reviews/<review-id>.<ext>` on the serving Mac and opens it with `image_editor_app` from validated `preview-settings.json`. "Open image" reuses the same copy and launch policy. `--disable-image-editor-launch`, or `allow_shared_viewer_execution=false` on a non-loopback listener or LAN session, preserves the copy and displays why launching was suppressed. Invalid settings are rejected before copying. Missing apps, launch failures, and timeouts preserve the copy and draft, show a warning, and allow retrying. The original image is never modified. Automated tests mock or explicitly disable editor launching.

An image review is saved as a draft and shows a thumbnail, relative path, body editor, and "Open image", "OCR", and "Save" buttons. Until saved, it is excluded from review ingestion (`ingest-review`) and the resolution gate (`check-gates`). Image files and text comments can be re-edited from the review list.

OCR sends the saved image-review copy to the Gemini Interactions API and returns the text written in the image, preserving the original text and line breaks. The result is inserted into the body editor; an overwrite confirmation is shown only when a body already exists. On failure the body is left unchanged and an error is shown. The API key is injected temporarily through Secret Broker; OCR fails closed when approval or hash verification fails. The key and image content never appear in logs or return values.

`publish` embeds image-review records (thumbnail as data URI, relative path, and body) into the published HTML so the review record remains readable in a single HTML file.
