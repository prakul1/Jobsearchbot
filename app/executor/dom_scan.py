from __future__ import annotations

from dataclasses import dataclass
from typing import Union

from playwright.sync_api import FrameLocator, Locator, Page

# Greenhouse sometimes embeds the application form in an iframe; everything
# here works against either the top-level Page or a FrameLocator scoped to
# that iframe, since both expose the same .locator() API.
Scope = Union[Page, FrameLocator]


@dataclass
class TextFieldDescriptor:
    label_text: str
    input_type: str  # text/email/tel/textarea/select/file/...
    required: bool
    locator: Locator


@dataclass
class RadioGroupDescriptor:
    question_text: str
    required: bool
    options: list[tuple[str, Locator]]  # (option label text, radio input locator)


def _css_id_escape(raw_id: str) -> str:
    return raw_id.replace(":", r"\:").replace(".", r"\.").replace("[", r"\[").replace("]", r"\]")


def scan_text_fields(scope: Scope) -> list[TextFieldDescriptor]:
    """Finds every <label for="..."> (or label-wrapping-input) within scope
    and pairs it with its input/select/textarea, skipping radio/checkbox
    inputs which are handled separately by scan_radio_groups."""
    fields: list[TextFieldDescriptor] = []
    labels = scope.locator("label")

    for i in range(labels.count()):
        label = labels.nth(i)
        label_text = label.inner_text().strip()
        if not label_text:
            continue

        input_locator: Locator | None = None
        for_id = label.get_attribute("for")
        if for_id:
            candidate = scope.locator(f"#{_css_id_escape(for_id)}")
            if candidate.count() > 0:
                input_locator = candidate.first
        if input_locator is None:
            nested = label.locator("input, select, textarea")
            if nested.count() > 0:
                input_locator = nested.first
        if input_locator is None:
            continue

        try:
            tag = input_locator.evaluate("el => el.tagName.toLowerCase()")
            raw_type = input_locator.evaluate("el => el.type || ''")
            required = bool(
                input_locator.evaluate(
                    "el => el.required === true || el.getAttribute('aria-required') === 'true'"
                )
            )
        except Exception:
            continue

        if raw_type in ("radio", "checkbox"):
            continue

        input_type = raw_type if tag == "input" else tag  # "select" / "textarea"
        fields.append(
            TextFieldDescriptor(
                label_text=label_text, input_type=input_type, required=required, locator=input_locator
            )
        )

    return fields


def scan_radio_groups(scope: Scope) -> list[RadioGroupDescriptor]:
    """Finds <fieldset><legend>Question</legend> groups of radio inputs --
    the common pattern for yes/no screening questions on Greenhouse/Lever
    application forms."""
    groups: list[RadioGroupDescriptor] = []
    fieldsets = scope.locator("fieldset")

    for i in range(fieldsets.count()):
        fieldset = fieldsets.nth(i)
        radios = fieldset.locator("input[type='radio']")
        if radios.count() == 0:
            continue

        legend = fieldset.locator("legend")
        question_text = legend.first.inner_text().strip() if legend.count() > 0 else ""
        if not question_text:
            continue

        options: list[tuple[str, Locator]] = []
        for j in range(radios.count()):
            radio = radios.nth(j)
            radio_id = radio.get_attribute("id")
            option_label = ""
            if radio_id:
                option_label_locator = fieldset.locator(f"label[for='{radio_id}']")
                if option_label_locator.count() > 0:
                    option_label = option_label_locator.first.inner_text().strip()
            options.append((option_label, radio))

        try:
            required = bool(
                fieldset.evaluate(
                    "el => el.querySelector('[required]') !== null || "
                    "el.getAttribute('aria-required') === 'true'"
                )
            ) or question_text.strip().endswith("*")
        except Exception:
            required = False

        groups.append(RadioGroupDescriptor(question_text=question_text, required=required, options=options))

    return groups


def scan_file_upload_groups(scope: Scope) -> list[TextFieldDescriptor]:
    """Greenhouse's newer application form wraps resume/cover-letter
    uploads as `<div role="group" aria-labelledby="upload-label-resume"
    aria-required="true">` with a heading div holding the real label text
    ("Resume/CV") and a visually-hidden `<label for="resume">Attach</label>`
    on the actual file input, whose own `required` attribute is unset --
    required-ness lives on the group instead. A plain label/input scan
    reads that input's label as "Attach" (matches nothing) and required as
    false, so it silently skips a required resume upload instead of
    flagging it. This targets that group pattern directly."""
    fields: list[TextFieldDescriptor] = []
    groups = scope.locator("[role='group'][aria-labelledby]")

    for i in range(groups.count()):
        group = groups.nth(i)
        labelledby_id = group.get_attribute("aria-labelledby")
        if not labelledby_id:
            continue
        heading = scope.locator(f"#{_css_id_escape(labelledby_id)}")
        if heading.count() == 0:
            continue
        label_text = heading.first.inner_text().strip()

        file_input = group.locator("input[type='file']")
        if file_input.count() == 0:
            continue

        required = group.get_attribute("aria-required") == "true"
        fields.append(
            TextFieldDescriptor(label_text=label_text, input_type="file", required=required, locator=file_input.first)
        )

    return fields


def scan_all_fields(scope: Scope) -> list[TextFieldDescriptor]:
    """scan_text_fields, but with file inputs that are better-described by
    an aria-group (see scan_file_upload_groups) replaced by that more
    accurate label/required-ness instead of being double-counted."""
    generic = scan_text_fields(scope)
    grouped = scan_file_upload_groups(scope)
    grouped_ids = {gid for f in grouped if (gid := f.locator.get_attribute("id"))}

    filtered_generic = [
        f
        for f in generic
        if not (f.input_type == "file" and f.locator.get_attribute("id") in grouped_ids)
    ]
    return filtered_generic + grouped


def select_options_text(select_locator: Locator) -> list[str]:
    return select_locator.locator("option").all_inner_texts()
