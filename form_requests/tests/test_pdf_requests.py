"""US-15 with a PDF: a learner sends a blank PDF form with its link, and its
questions become a practice copy for a Form Reviewer to check."""
from django.core.files.uploadedfile import SimpleUploadedFile

from form_requests.models import FormRequest
from reviewer import pdf_import
from reviewer.models import PracticeForm, ReviewNotification
from reviewer.tests.test_pdf_import import make_pdf

from . import test_form_requests as base

PDF_LINK = "https://agency.example.gov/forms/claim.pdf"


def claim_pdf():
    return make_pdf(widgets=[
        {"kind": "/Tx", "name": "name", "rect": (100, 700, 300, 715), "tooltip": "Full name", "flags": pdf_import.REQUIRED},
        {"kind": "/Tx", "name": "email", "rect": (100, 670, 300, 685), "tooltip": "Email address"},
    ], title="Fictional Benefits Claim")


class _Fixtures:
    # Borrow the set-up and helpers without running the base tests twice.
    setUpTestData = classmethod(base.FormRequestTests.setUpTestData.__func__)
    client_for = base.FormRequestTests.client_for
    setUp = base.FormRequestTests.setUp
    send = base.FormRequestTests.send
    ask = base.FormRequestTests.ask
    form = base.FormRequestTests.form
    mine = base.FormRequestTests.mine


class PdfFormRequestTests(_Fixtures, base.TestCase):
    def send_pdf(self, client=None, data=None, url=PDF_LINK, note="", name="claim.pdf"):
        client = client or self.maya
        body = {"url": url, "note": note}
        if data is not False:
            body["file"] = SimpleUploadedFile(name, claim_pdf() if data is None else data, content_type="application/pdf")
        return client.post(base.URL, body, format="multipart", HTTP_X_CSRFTOKEN=client.cookies["csrftoken"].value)

    def test_a_pdf_becomes_a_practice_copy_waiting_for_review(self):
        response = self.send_pdf(note="The paper version is hard to read.")
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual((response.data["state"], response.data["pdfQuestions"], response.data["url"]), ("AWAITING_REVIEW", 2, PDF_LINK))
        form = PracticeForm.objects.get()
        self.assertEqual((form.title, form.status, form.source_url), ("Fictional Benefits Claim", "AWAITING_REVIEW", PDF_LINK))
        self.assertEqual([(f.label, f.input_type, f.required) for f in form.fields.order_by("position")],
                         [("Full name", "text", True), ("Email address", "email", False)])
        self.assertTrue(ReviewNotification.objects.filter(practice_form=form).exists())
        saved = FormRequest.objects.get()
        self.assertEqual((saved.status, saved.form, saved.note), ("LINKED", form, "The paper version is hard to read."))
        # The reviewer sees it in the normal queue.
        queue = self.rita.get("/api/review/forms").data
        self.assertIn(str(form.pk), [str(row["id"]) for row in queue])

    def test_other_learners_waiting_for_the_same_link_follow_the_new_copy(self):
        self.ask(self.noor, url=PDF_LINK)
        self.assertEqual(self.send_pdf().status_code, 201)
        self.assertEqual(self.mine(self.noor)[0]["state"], "AWAITING_REVIEW")

    def test_a_pdf_that_cannot_be_read_creates_nothing(self):
        for data, status, code in ((make_pdf(), 422, "SCANNED_PDF"), (b"GIF89a not a pdf", 400, "NOT_A_PDF")):
            with self.subTest(code=code):
                response = self.send_pdf(data=data)
                self.assertEqual((response.status_code, response.data["error"]), (status, code))
                self.assertTrue(response.data["message"])
        self.assertFalse(FormRequest.objects.exists())
        self.assertFalse(PracticeForm.objects.exists())

    def test_a_pdf_still_needs_a_valid_link(self):
        response = self.send_pdf(url="agency.example.gov/claim.pdf")
        self.assertEqual(response.status_code, 400)
        self.assertIn("url", response.data)
        self.assertFalse(PracticeForm.objects.exists())

    def test_a_large_pdf_is_refused(self):
        response = self.send_pdf(data=b"%PDF-1.7" + b"0" * (4 * 1024 * 1024))
        self.assertEqual((response.status_code, response.data["error"]), (413, "PDF_TOO_LARGE"))
        self.assertFalse(FormRequest.objects.exists())

    def test_a_copy_already_waiting_for_review_is_reused_without_reading_the_pdf(self):
        pending = self.form(url=PDF_LINK)
        response = self.send_pdf(data=b"not even a pdf")
        self.assertEqual((response.status_code, response.data["state"]), (201, "AWAITING_REVIEW"))
        self.assertNotIn("pdfQuestions", response.data)
        self.assertEqual(FormRequest.objects.get().form, pending)
        self.assertEqual(PracticeForm.objects.count(), 1)

    def test_a_published_form_is_offered_instead(self):
        published = self.form(status="APPROVED", url=PDF_LINK)
        response = self.send_pdf()
        self.assertEqual((response.status_code, response.data["error"], response.data["formId"]), (409, "FORM_ALREADY_AVAILABLE", str(published.pk)))
        self.assertEqual(PracticeForm.objects.count(), 1)

    def test_the_same_learner_cannot_send_it_twice(self):
        self.send_pdf()
        response = self.send_pdf()
        self.assertEqual((response.status_code, response.data["error"]), (409, "REQUEST_ALREADY_OPEN"))
        self.assertEqual(PracticeForm.objects.count(), 1)

    def test_only_learners_can_send_a_pdf(self):
        for name in ("ines", "rita"):
            with self.subTest(caller=name):
                self.assertEqual(self.send_pdf(self.client_for(name)).status_code, 403)
        self.assertFalse(PracticeForm.objects.exists())
