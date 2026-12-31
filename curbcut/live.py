"""Live mode (CURBCUT_LIVE=1 and ANTHROPIC_API_KEY): Claude drafts alt text, button names and link
sentences. fixes.check_draft decides whether a draft is offered, exactly as for the sample
drafts in sample_drafts.json, which the demo and the tests use."""
import base64
import json
import os

MODEL = "claude-opus-5-6"
SCHEMA = {"type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"], "additionalProperties": False}
ASK = {"alt": "Write alt text for this image: one sentence under 125 characters, saying what it shows for this page's purpose. "
              "Don't start with 'image of'. State no number or name you can't see or read in the notes.",
       "name": "Write an accessible name (2 to 40 characters) for this icon-only button, from the surrounding form. Don't say 'button'.",
       "link": "Rewrite this link text so it says where the link goes, using the destination page's heading. Under 60 characters."}


def draft(kind, context, image_bytes=None, media_type="image/jpeg"):
    if os.environ.get("CURBCUT_LIVE") != "1":
        raise RuntimeError("live mode is off; set CURBCUT_LIVE=1 and ANTHROPIC_API_KEY")
    import anthropic
    content = []
    if image_bytes:
        content.append({"type": "image", "source": {"type": "base64", "media_type": media_type,
                                                    "data": base64.b64encode(image_bytes).decode()}})
    content.append({"type": "text", "text": f"{ASK[kind]}\n\nCONTEXT:\n{context[:4000]}"})
    msg = anthropic.Anthropic(timeout=30, max_retries=2).beta.messages.create(
        model=MODEL, max_tokens=4000, betas=["server-side-fallback-2026-07-01"], fallbacks="default",
        output_config={"effort": "low", "format": {"type": "json_schema", "schema": SCHEMA}},
        messages=[{"role": "user", "content": content}])
    if msg.stop_reason != "end_turn":  # refused, cut short or outside the schema: no draft, a person writes it
        raise RuntimeError(f"no draft: {msg.stop_reason}")
    return json.loads(next(b.text for b in msg.content if b.type == "text"))["text"]
