"""Importing a PDF form: fillable fields, XFA captions, page layout, and the upload API.

The PDFs are built here, so each test shows exactly what the file contains.
"""
from io import BytesIO

from django.contrib.auth.models import Group, User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from pypdf import PdfWriter
from pypdf.generic import (
    ArrayObject, DecodedStreamObject, DictionaryObject, FloatObject, NameObject, NumberObject, TextStringObject,
)
from rest_framework.test import APIClient

from reviewer import pdf_import
from reviewer.models import FormStatus, PracticeForm, ReviewNotification
from reviewer.pdf_import import PdfImportError, clean_label, read_pdf
from reviewer.permissions import FORM_REVIEWER_GROUP


def _escape(text):
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def make_pdf(widgets=(), text=(), boxes=(), rules=(), title=None, xfa_template=None, password=None):
    """A one-page PDF.

    widgets: dicts with kind (/Tx, /Btn, /Ch, /Sig), name, rect, and optional flags,
             tooltip, options, states (on-states of a button), max_length, kids (radio buttons).
    text:    (x, y, string) drawn in Helvetica 10.
    boxes:   (x, y, size) squares; rules: (x, y, width) lines.
    """
    writer = PdfWriter()
    page = writer.add_blank_page(612, 792)
    ops = [f"BT /F1 10 Tf {x} {y} Td ({_escape(s)}) Tj ET" for x, y, s in text]
    ops += [f"{x} {y} {size} {size} re S" for x, y, size in boxes]
    ops += [f"{x} {y} m {x + width} {y} l S" for x, y, width in rules]
    content = DecodedStreamObject()
    content.set_data("\n".join(ops).encode("latin-1"))
    page[NameObject("/Contents")] = writer._add_object(content)
    font = DictionaryObject({NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"),
                             NameObject("/BaseFont"): NameObject("/Helvetica")})
    page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})})

    def appearance(states):
        normal = DictionaryObject({NameObject("/Off"): writer._add_object(DecodedStreamObject())})
        for state in states:
            normal[NameObject(f"/{state}")] = writer._add_object(DecodedStreamObject())
        return DictionaryObject({NameObject("/N"): normal})

    def widget_dict(rect, states=None):
        widget = DictionaryObject({
            NameObject("/Type"): NameObject("/Annot"), NameObject("/Subtype"): NameObject("/Widget"),
            NameObject("/Rect"): ArrayObject([FloatObject(v) for v in rect]),
        })
        if states:
            widget[NameObject("/AP")] = appearance(states)
        return widget

    annotations, fields = ArrayObject(), ArrayObject()
    for spec in widgets:
        if spec.get("kids"):  # a radio group: one field, one widget per button
            parent = DictionaryObject({NameObject("/FT"): NameObject("/Btn"), NameObject("/T"): TextStringObject(spec["name"]),
                                       NameObject("/Ff"): NumberObject(spec.get("flags", 0) | pdf_import.RADIO)})
            parent_ref = writer._add_object(parent)
            kids = ArrayObject()
            for rect, state in spec["kids"]:
                kid = widget_dict(rect, [state])
                kid[NameObject("/Parent")] = parent_ref
                kid_ref = writer._add_object(kid)
                kids.append(kid_ref)
                annotations.append(kid_ref)
            parent[NameObject("/Kids")] = kids
            fields.append(parent_ref)
            continue
        widget = widget_dict(spec["rect"], spec.get("states"))
        widget[NameObject("/FT")] = NameObject(spec["kind"])
        widget[NameObject("/T")] = TextStringObject(spec["name"])
        if spec.get("flags"):
            widget[NameObject("/Ff")] = NumberObject(spec["flags"])
        if spec.get("tooltip"):
            widget[NameObject("/TU")] = TextStringObject(spec["tooltip"])
        if spec.get("max_length"):
            widget[NameObject("/MaxLen")] = NumberObject(spec["max_length"])
        if spec.get("options"):
            widget[NameObject("/Opt")] = ArrayObject(
                ArrayObject([TextStringObject(a), TextStringObject(b)]) if isinstance(o := option, tuple) and (a := o[0]) and (b := o[1])
                else TextStringObject(option) for option in spec["options"]
            )
        if spec.get("hidden"):
            widget[NameObject("/F")] = NumberObject(pdf_import.HIDDEN)
        ref = writer._add_object(widget)
        annotations.append(ref)
        fields.append(ref)
    if annotations:
        page[NameObject("/Annots")] = annotations
    if fields:
        acro = DictionaryObject({NameObject("/Fields"): fields})
        if xfa_template:
            stream = DecodedStreamObject()
            stream.set_data(xfa_template.encode())
            acro[NameObject("/XFA")] = ArrayObject([TextStringObject("template"), writer._add_object(stream)])
        writer._root_object[NameObject("/AcroForm")] = writer._add_object(acro)
    if title:
        writer.add_metadata({"/Title": title})
    if password:
        writer.encrypt(user_password=password, owner_password=password + "-owner")
    out = BytesIO()
    writer.write(out)
    return out.getvalue()


def by_label(result):
    return {field["label"]: field for field in result["fields"]}


class FillablePdfTests(TestCase):
    def test_fields_keep_their_type_choices_length_and_required_flag(self):
        result = read_pdf(make_pdf(widgets=[
            {"kind": "/Tx", "name": "name", "rect": (100, 700, 300, 715), "tooltip": "Section 1., Enter Full Legal Name.",
             "flags": pdf_import.REQUIRED, "max_length": 60},
            {"kind": "/Tx", "name": "story", "rect": (100, 600, 300, 680), "tooltip": "Why do you want to volunteer?",
             "flags": pdf_import.MULTILINE},
            {"kind": "/Tx", "name": "mail", "rect": (100, 560, 300, 575), "tooltip": "E-mail address"},
            {"kind": "/Tx", "name": "tel", "rect": (100, 530, 300, 545), "tooltip": "Daytime telephone number"},
            {"kind": "/Tx", "name": "dob", "rect": (100, 500, 300, 515), "tooltip": "Date of birth (mm/dd/yyyy)"},
            {"kind": "/Ch", "name": "state", "rect": (100, 470, 200, 485), "tooltip": "State",
             "options": [("NY", "New York"), ("NJ", "New Jersey")]},
            {"kind": "/Btn", "name": "agree", "rect": (100, 440, 110, 450), "tooltip": "I agree to the terms", "states": ["Yes"]},
            {"name": "shift", "kids": [((100, 410, 110, 420), "Morning"), ((200, 410, 210, 420), "Evening")]},
        ]), "volunteer.pdf")
        fields = by_label(result)
        self.assertEqual(fields["Full Legal Name"],
                         {"position": 1, "label": "Full Legal Name", "input_type": "text", "required": True, "validation": {"maxLength": 60}})
        self.assertEqual(fields["Why do you want to volunteer?"]["input_type"], "textarea")
        self.assertEqual(fields["E-mail address"]["input_type"], "email")
        self.assertEqual(fields["Daytime telephone number"]["input_type"], "tel")
        self.assertEqual(fields["Date of birth (mm/dd/yyyy)"]["input_type"], "date")
        self.assertEqual(fields["State"]["validation"], {"allowedValues": ["New York", "New Jersey"]})
        self.assertEqual(fields["I agree to the terms"]["input_type"], "checkbox")
        shift = result["fields"][-1]
        self.assertEqual((shift["input_type"], shift["validation"]), ("select", {"allowedValues": ["Morning", "Evening"]}))
        self.assertEqual([f["position"] for f in result["fields"]], list(range(1, 9)))  # top to bottom
        self.assertEqual(result["title"], "volunteer")
        self.assertEqual(result["report"]["method"], "fillable")

    def test_signatures_read_only_hidden_and_buttons_are_not_questions(self):
        result = read_pdf(make_pdf(widgets=[
            {"kind": "/Tx", "name": "name", "rect": (100, 700, 300, 715), "tooltip": "Name"},
            {"kind": "/Sig", "name": "sig", "rect": (100, 650, 300, 665), "tooltip": "Signature"},
            {"kind": "/Tx", "name": "total", "rect": (100, 600, 300, 615), "tooltip": "Total", "flags": pdf_import.READ_ONLY},
            {"kind": "/Btn", "name": "print", "rect": (100, 550, 150, 565), "tooltip": "Print", "flags": pdf_import.PUSHBUTTON},
            {"kind": "/Tx", "name": "secret", "rect": (100, 500, 300, 515), "tooltip": "Hidden", "hidden": True},
        ]))
        self.assertEqual([f["label"] for f in result["fields"]], ["Name"])
        self.assertEqual({s["reason"] for s in result["report"]["skipped"]}, {"signature", "read-only (the form fills it in)"})

    def test_a_field_without_a_tooltip_takes_the_words_printed_beside_it(self):
        result = read_pdf(make_pdf(
            widgets=[{"kind": "/Tx", "name": "f1_01[0]", "rect": (150, 700, 400, 715)},
                     {"kind": "/Btn", "name": "c1_1[0]", "rect": (72, 650, 82, 660), "states": ["1"]}],
            text=[(72, 704, "Home address"), (88, 652, "I rent my home")],
        ))
        self.assertEqual([(f["label"], f["input_type"]) for f in result["fields"]],
                         [("Home address", "text"), ("I rent my home", "checkbox")])
        self.assertEqual(result["report"]["labelSources"], {"nearby": 2})

    def test_same_named_boxes_with_different_values_become_one_choice(self):
        boxes = [{"kind": "/Btn", "name": f"c1_1[{i}]", "rect": (72 + 120 * i, 600, 82 + 120 * i, 610), "states": [str(i + 1)]}
                 for i in range(3)]
        result = read_pdf(make_pdf(widgets=boxes, text=[
            (72, 620, "3a Check the appropriate box for your tax classification"),
            (88, 602, "Individual"), (208, 602, "Partnership"), (328, 602, "Trust"),
        ]))
        self.assertEqual(result["fields"], [{
            "position": 1, "label": "3a. Check the appropriate box for your tax classification", "input_type": "select",
            "required": False, "validation": {"allowedValues": ["Individual", "Partnership", "Trust"]},
        }])

    def test_a_section_title_repeated_in_every_tooltip_is_dropped(self):
        widgets = [{"kind": "/Tx", "name": f"q{i}", "rect": (100, 700 - 30 * i, 300, 715 - 30 * i),
                    "tooltip": f"Applicant Details. {label}"} for i, label in enumerate(["First name", "Last name", "City"])]
        self.assertEqual([f["label"] for f in read_pdf(make_pdf(widgets=widgets))["fields"]], ["First name", "Last name", "City"])

    def test_xfa_captions_label_fields_that_only_have_machine_names(self):
        template = """<template xmlns="http://www.xfa.org/schema/xfa-template/3.3/"><subform name="form1"><subform name="Page1">
          <field name="f1_01"><ui><textEdit/></ui><caption><value><text>1 Name of applicant. An entry is required. (Use your legal name.)</text></value></caption></field>
          <field name="f1_02"><ui><textEdit/></ui><caption><value><text>$</text></value></caption></field>
          <field name="f1_03"><ui><dateTimeEdit/></ui><caption><value><text>Start date</text></value></caption></field>
        </subform></subform></template>"""
        result = read_pdf(make_pdf(
            widgets=[{"kind": "/Tx", "name": "form1[0].Page1[0].f1_01[0]", "rect": (100, 700, 400, 715)},
                     {"kind": "/Tx", "name": "form1[0].Page1[0].f1_02[0]", "rect": (400, 650, 500, 665)},
                     {"kind": "/Tx", "name": "form1[0].Page1[0].f1_03[0]", "rect": (100, 600, 300, 615)}],
            text=[(72, 654, "Annual income from all jobs")],
            xfa_template=template,
        ))
        self.assertEqual([(f["label"], f["input_type"], f["required"]) for f in result["fields"]], [
            ("1. Name of applicant", "text", True),
            ("Annual income from all jobs", "number", False),  # "$" alone is no label: the printed words are
            ("Start date", "date", False),
        ])
        self.assertTrue(result["report"]["xfa"])


class LayoutPdfTests(TestCase):
    def test_blanks_boxes_and_labelled_lines_on_a_form_that_is_not_fillable(self):
        result = read_pdf(make_pdf(
            text=[(72, 700, "Full name ____________  Date of birth ________"),
                  (90, 650, "I have a valid driving licence"),
                  (72, 600, "Employer:")],
            boxes=[(72, 648, 10)],
            rules=[(125, 600, 200)],
            title="Fictional Housing Application",
        ))
        self.assertEqual([(f["label"], f["input_type"]) for f in result["fields"]], [
            ("Full name", "text"), ("Date of birth", "date"), ("I have a valid driving licence", "checkbox"), ("Employer", "text"),
        ])
        self.assertEqual(result["report"]["method"], "layout")
        self.assertEqual(result["title"], "Fictional Housing Application")


class UnreadablePdfTests(TestCase):
    def assertRefused(self, data, code):
        with self.assertRaises(PdfImportError) as caught:
            read_pdf(data)
        self.assertEqual(caught.exception.code, code)
        return caught.exception

    def test_a_scanned_page_is_explained(self):
        error = self.assertRefused(make_pdf(), "SCANNED_PDF")
        self.assertIn("add the questions by hand", error.message)

    def test_text_with_no_questions(self):
        self.assertRefused(make_pdf(text=[(72, 700, "Instructions for this form")]), "NO_QUESTIONS_FOUND")

    def test_not_a_pdf_too_large_and_password_protected(self):
        self.assertEqual(self.assertRefused(b"GIF89a not a pdf", "NOT_A_PDF").status, 400)
        self.assertEqual(self.assertRefused(b"%PDF-1.7" + b"0" * pdf_import.MAX_BYTES, "PDF_TOO_LARGE").status, 413)
        locked = make_pdf(widgets=[{"kind": "/Tx", "name": "n", "rect": (100, 700, 300, 715), "tooltip": "Name"}], password="secret")
        self.assertRefused(locked, "ENCRYPTED_PDF")

    def test_a_damaged_pdf(self):
        self.assertRefused(b"%PDF-1.7\n this is not really a pdf", "UNREADABLE_PDF")


class LabelTests(TestCase):
    def test_labels_are_short_and_plain(self):
        self.assertEqual(clean_label("Section 1., Enter First Name (Given Name)."), "First Name (Given Name)")
        self.assertEqual(clean_label("1 Name of entity/individual. An entry is required. " + "x " * 80), "1. Name of entity/individual")
        self.assertEqual(clean_label("3(b) Multiply the number of other dependents by $500. $"), "3(b) Multiply the number of other dependents by $500")
        self.assertEqual(clean_label("  please   type your city  "), "City")
        self.assertEqual(clean_label("Taxpayer Identification Number (T I N)"), "Taxpayer Identification Number (TIN)")


class PdfImportApiTests(TestCase):
    url = "/api/review/forms/pdf"

    def setUp(self):
        self.reviewer = User.objects.create_user(username="reviewer", password="test-password")
        self.reviewer.groups.add(Group.objects.create(name=FORM_REVIEWER_GROUP))
        self.client = APIClient()
        self.client.force_login(self.reviewer)

    def upload(self, data=None, **fields):
        """data=False sends no file at all."""
        data = data if data is not None else make_pdf(widgets=[
            {"kind": "/Tx", "name": "name", "rect": (100, 700, 300, 715), "tooltip": "Full name", "flags": pdf_import.REQUIRED},
            {"kind": "/Sig", "name": "sig", "rect": (100, 650, 300, 665)},
        ], title="Fictional Benefits Claim")
        body = {"source_url": "https://agency.example.gov/forms/claim.pdf", **fields}
        if data is not False:
            body["file"] = SimpleUploadedFile("claim.pdf", data, content_type="application/pdf")
        return self.client.post(self.url, body, format="multipart")

    def test_an_uploaded_pdf_becomes_a_form_awaiting_review(self):
        response = self.upload(categories="Benefits, Government")
        self.assertEqual(response.status_code, 201, response.data)
        form = PracticeForm.objects.get(pk=response.data["id"])
        self.assertEqual((form.title, form.status, form.source_url), (
            "Fictional Benefits Claim", FormStatus.AWAITING_REVIEW, "https://agency.example.gov/forms/claim.pdf"))
        self.assertEqual(form.categories, ["Benefits", "Government"])
        self.assertEqual([(f.label, f.input_type, f.required) for f in form.fields.all()], [("Full name", "text", True)])
        self.assertTrue(ReviewNotification.objects.filter(practice_form=form).exists())
        self.assertEqual(response.data["import_report"]["skippedCount"], 1)

    def test_the_reviewer_can_name_the_form(self):
        self.assertEqual(self.upload(title="Claim for benefits").data["title"], "Claim for benefits")

    def test_problems_are_explained_and_create_nothing(self):
        self.assertEqual(self.upload(data=False).status_code, 400)
        missing_link = self.client.post(self.url, {"file": SimpleUploadedFile("a.pdf", make_pdf(), "application/pdf")}, format="multipart")
        self.assertEqual(missing_link.status_code, 400)
        scanned = self.upload(data=make_pdf())
        self.assertEqual((scanned.status_code, scanned.data["error"]), (422, "SCANNED_PDF"))
        self.assertEqual(self.upload(data=b"plain text").status_code, 400)
        self.assertFalse(PracticeForm.objects.exists())

    def test_the_same_source_is_not_queued_twice(self):
        self.assertEqual(self.upload().status_code, 201)
        second = self.upload()
        self.assertEqual((second.status_code, second.data["error"]), (409, "DUPLICATE_PENDING_IMPORT"))

    def test_only_form_reviewers_can_import(self):
        learner = User.objects.create_user(username="learner", password="test-password")
        learner.groups.add(Group.objects.create(name="LEARNER"))
        self.client.force_login(learner)
        self.assertEqual(self.upload().status_code, 403)
        self.client.logout()
        self.assertEqual(self.upload().status_code, 401)
        self.assertFalse(PracticeForm.objects.exists())
