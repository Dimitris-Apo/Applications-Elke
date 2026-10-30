from accounts.models import ELKE_GROUP, EVALUATOR_GROUP, Token
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from smtplib import SMTPException
from unittest import mock
from .models import Application, Evaluation, Program, Publication, StudyCertificate
import datetime
import os
import shutil
import tempfile

User = get_user_model()

def pdf(name = 'file.pdf'):
    return SimpleUploadedFile(name, b'%PDF-1.4 test', content_type = 'application/pdf')

def body(response):
    return b''.join(response.streaming_content)

def make_user(email, *groups):
    user = User.objects.create_user(
        username = email, email = email, password = 'S3cret-pass-phrase', first_name = 'Test', last_name = 'User',
        date_of_birth = datetime.date(1990, 1, 1), phone = '2100000000', address = 'Athens')
    for name in groups:
        user.groups.add(Group.objects.get(name = name))
    return user


class BaseTestCase(TestCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.media_root = tempfile.mkdtemp()
        cls.media_override = override_settings(MEDIA_ROOT = cls.media_root)
        cls.media_override.enable()

    @classmethod
    def tearDownClass(cls):
        cls.media_override.disable()
        shutil.rmtree(cls.media_root, ignore_errors = True)
        super().tearDownClass()

    def setUp(self):
        self.candidate = make_user('candidate@example.com')
        self.other = make_user('other@example.com')
        self.elke = make_user('elke@example.com', ELKE_GROUP)
        self.evaluator = make_user('evaluator@example.com', EVALUATOR_GROUP)
        self.program = Program.objects.create(
            title = 'Research', code = 'R1', deadline = timezone.now() + datetime.timedelta(days = 10))
        self.study = StudyCertificate.objects.create(
            candidate = self.candidate, title = 'BSc', institution = 'HUA', year = 2015, document = pdf())

    def make_application(self, status = Application.Status.SUBMITTED):
        application = Application.objects.create(
            program = self.program, candidate = self.candidate, status = status, application_document = pdf())
        application.study_certificates.add(self.study)
        return application


class RegistrationTests(BaseTestCase):

    def register(self, email = 'new@example.com'):
        return self.client.post(reverse('register'), {'email': email})

    def details(self, **overrides):
        data = {'first_name': 'A', 'last_name': 'B', 'date_of_birth': '1990-05-01', 'phone': '210',
                'address': 'Street 1', 'password1': 'Correct-horse-9', 'password2': 'Correct-horse-9'}
        data.update(overrides)
        return data

    def test_link_is_mailed_and_works_only_once(self):
        self.register('New@Example.com')
        self.assertEqual(len(mail.outbox), 1)
        token = Token.objects.get(externalMail = 'new@example.com')
        self.assertIn(token.token, mail.outbox[0].body)

        url = reverse('register_confirm', args = [token.token])
        self.assertEqual(self.client.get(url).status_code, 200)
        response = self.client.post(url, self.details())
        self.assertRedirects(response, reverse('applications:home'), fetch_redirect_response = False)

        user = User.objects.get(email = 'new@example.com')
        self.assertEqual(user.username, 'new@example.com')
        self.assertTrue(user.has_complete_profile)

        self.client.logout()
        self.assertEqual(self.client.get(url).status_code, 410)

    def test_registered_candidate_can_log_in(self):
        self.register()
        token = Token.objects.get(externalMail = 'new@example.com')
        self.client.post(reverse('register_confirm', args = [token.token]), self.details())
        self.client.logout()

        response = self.client.post(reverse('login'), {'username': 'NEW@example.com', 'password': 'Correct-horse-9'})
        self.assertEqual(response.status_code, 302)

    def test_university_addresses_are_refused(self):
        for email in ('someone@hua.gr', 'SomeOne@HUA.GR'):
            response = self.register(email)
            self.assertEqual(response.status_code, 200)
            self.assertTrue(response.context['form'].errors)
        self.assertEqual(len(mail.outbox), 0)

    def test_registered_address_gets_no_mail_and_no_hint(self):
        response = self.register('candidate@example.com')
        self.assertTemplateUsed(response, 'accounts/register_sent.html')
        self.assertEqual(len(mail.outbox), 0)

    def test_expired_link_is_refused(self):
        self.register()
        token = Token.objects.get(externalMail = 'new@example.com')
        token.expiration = timezone.now() - datetime.timedelta(minutes = 1)
        token.save()
        response = self.client.post(reverse('register_confirm', args = [token.token]), self.details())
        self.assertEqual(response.status_code, 410)
        self.assertFalse(User.objects.filter(email = 'new@example.com').exists())

    def test_weak_or_mismatched_password_is_refused(self):
        self.register()
        token = Token.objects.get(externalMail = 'new@example.com')
        url = reverse('register_confirm', args = [token.token])
        self.assertEqual(self.client.post(url, self.details(password1 = '123', password2 = '123')).status_code, 200)
        self.assertEqual(self.client.post(url, self.details(password2 = 'Different-horse-9')).status_code, 200)
        self.assertFalse(User.objects.filter(email = 'new@example.com').exists())

    def test_password_reset_mails_a_link(self):
        response = self.client.post(reverse('password_reset'), {'email': 'candidate@example.com'})
        self.assertRedirects(response, reverse('password_reset_done'))
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('/accounts/reset/', mail.outbox[0].body)


class ProgramTests(BaseTestCase):

    def test_anonymous_visitors_see_only_open_programs(self):
        Program.objects.create(title = 'Closed', code = 'R2', deadline = timezone.now() - datetime.timedelta(days = 1))
        Program.objects.create(title = 'Hidden', code = 'R3', is_active = False,
                               deadline = timezone.now() + datetime.timedelta(days = 1))
        response = self.client.get(reverse('applications:programs'))
        self.assertEqual(list(response.context['programs']), [self.program])

    def test_elke_creates_a_program(self):
        self.client.force_login(self.elke)
        response = self.client.post(reverse('applications:manage_program_add'), {
            'title': 'New', 'code': 'R9', 'description': '', 'deadline': '2030-01-01T10:00', 'is_active': 'on'})
        self.assertRedirects(response, reverse('applications:manage_programs'))
        self.assertTrue(Program.objects.filter(code = 'R9').exists())

    def test_only_elke_manages_programs(self):
        self.client.force_login(self.candidate)
        self.assertEqual(self.client.get(reverse('applications:manage_programs')).status_code, 403)


class ApplyTests(BaseTestCase):

    def apply(self, **overrides):
        data = {'application_document': pdf(), 'study_certificates': [self.study.pk], 'comments': 'Hello'}
        data.update(overrides)
        return self.client.post(reverse('applications:apply', args = [self.program.pk]), data)

    def setUp(self):
        super().setUp()
        self.client.force_login(self.candidate)

    def test_candidate_applies_and_gets_a_mail(self):
        response = self.apply()
        application = Application.objects.get()
        self.assertRedirects(response, reverse('applications:application_detail', args = [application.pk]))
        self.assertEqual(application.status, Application.Status.SUBMITTED)
        self.assertEqual(list(application.study_certificates.all()), [self.study])
        self.assertEqual(mail.outbox[0].to, ['candidate@example.com'])
        self.assertIn('Υποβλήθηκε', mail.outbox[0].subject)

    def test_second_application_to_a_program_is_not_created(self):
        self.apply()
        self.apply()
        self.assertEqual(Application.objects.count(), 1)

    def test_closed_program_is_refused(self):
        self.program.deadline = timezone.now() - datetime.timedelta(days = 1)
        self.program.save()
        self.apply()
        self.assertEqual(Application.objects.count(), 0)

    def test_incomplete_profile_is_refused(self):
        User.objects.filter(pk = self.candidate.pk).update(phone = '')
        self.apply()
        self.assertEqual(Application.objects.count(), 0)

    def test_study_certificate_is_mandatory(self):
        self.apply(study_certificates = [])
        self.assertEqual(Application.objects.count(), 0)

    def test_documents_of_others_cannot_be_attached(self):
        foreign = StudyCertificate.objects.create(
            candidate = self.other, title = 'MSc', institution = 'HUA', year = 2016, document = pdf())
        response = self.apply(study_certificates = [foreign.pk])
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Application.objects.count(), 0)

    def test_non_pdf_upload_is_refused(self):
        renamed = SimpleUploadedFile('fake.pdf', b'<html>not a pdf</html>', content_type = 'application/pdf')
        self.apply(application_document = renamed)
        self.assertEqual(Application.objects.count(), 0)

    def test_candidate_sees_only_own_applications(self):
        application = self.make_application()
        self.assertEqual(list(self.client.get(reverse('applications:my_applications')).context['applications']), [application])
        self.client.force_login(self.other)
        self.assertEqual(len(self.client.get(reverse('applications:my_applications')).context['applications']), 0)
        url = reverse('applications:application_detail', args = [application.pk])
        self.assertEqual(self.client.get(url).status_code, 404)


class PortfolioTests(BaseTestCase):

    def setUp(self):
        super().setUp()
        self.client.force_login(self.candidate)

    def test_all_kinds_can_be_added(self):
        cases = {
            'studies': {'title': 'MSc', 'institution': 'HUA', 'year': 2018, 'document': pdf()},
            'seminars': {'title': 'GDPR', 'organizer': 'HUA', 'year': 2019, 'document': pdf()},
            'publications': {'title': 'Paper', 'authors': 'A, B', 'venue': 'Nature', 'year': 2020},
            'languages': {'language': 'English', 'level': 'C2', 'title': 'CPE', 'document': pdf()},
        }
        for kind, data in cases.items():
            response = self.client.post(reverse('applications:portfolio_add', args = [kind]), data)
            self.assertRedirects(response, reverse('applications:portfolio'), msg_prefix = kind)

    def test_publication_with_pdf_can_be_viewed(self):
        self.client.post(reverse('applications:portfolio_add', args = ['publications']), {
            'title': 'Paper', 'authors': 'A', 'venue': 'Nature', 'year': 2020, 'document': pdf()})
        publication = Publication.objects.get()
        response = self.client.get(reverse('applications:document_file', args = ['publications', publication.pk]))
        self.assertEqual(body(response), b'%PDF-1.4 test')

    def test_unknown_kind_is_not_found(self):
        self.assertEqual(self.client.get(reverse('applications:portfolio_add', args = ['nope'])).status_code, 404)

    def test_delete_removes_the_file(self):
        path = self.study.document.path
        self.assertTrue(os.path.exists(path))
        self.client.post(reverse('applications:portfolio_delete', args = ['studies', self.study.pk]))
        self.assertFalse(StudyCertificate.objects.filter(pk = self.study.pk).exists())
        self.assertFalse(os.path.exists(path))

    def test_attached_document_cannot_be_deleted(self):
        self.make_application()
        self.client.post(reverse('applications:portfolio_delete', args = ['studies', self.study.pk]))
        self.assertTrue(StudyCertificate.objects.filter(pk = self.study.pk).exists())

    def test_others_cannot_delete(self):
        self.client.force_login(self.other)
        response = self.client.post(reverse('applications:portfolio_delete', args = ['studies', self.study.pk]))
        self.assertEqual(response.status_code, 404)


class FileAccessTests(BaseTestCase):

    def status_for(self, user, url):
        self.client.force_login(user)
        return self.client.get(url).status_code

    def test_application_document(self):
        application = self.make_application()
        url = reverse('applications:application_file', args = [application.pk])
        self.assertEqual(self.status_for(self.candidate, url), 200)
        self.assertEqual(self.status_for(self.elke, url), 200)
        self.assertEqual(self.status_for(self.other, url), 403)
        self.assertEqual(self.status_for(self.evaluator, url), 403)

        application.status = Application.Status.UNDER_EVALUATION
        application.save()
        self.assertEqual(self.status_for(self.evaluator, url), 200)

        application.status = Application.Status.REJECTED
        application.save()
        self.assertEqual(self.status_for(self.evaluator, url), 403)

    def test_portfolio_document(self):
        url = reverse('applications:document_file', args = ['studies', self.study.pk])
        self.assertEqual(self.status_for(self.candidate, url), 200)
        # Not attached anywhere yet, so it stays private to its owner
        self.assertEqual(self.status_for(self.elke, url), 403)

        application = self.make_application()
        self.assertEqual(self.status_for(self.elke, url), 200)
        self.assertEqual(self.status_for(self.evaluator, url), 403)
        self.assertEqual(self.status_for(self.other, url), 403)

        application.status = Application.Status.UNDER_EVALUATION
        application.save()
        self.assertEqual(self.status_for(self.evaluator, url), 200)

    def test_anonymous_is_sent_to_login(self):
        application = self.make_application()
        response = self.client.get(reverse('applications:application_file', args = [application.pk]))
        self.assertEqual(response.status_code, 302)
        self.assertIn('login', response['Location'])


class EvaluationTests(BaseTestCase):

    def setUp(self):
        super().setUp()
        self.client.force_login(self.evaluator)

    def test_only_applications_under_evaluation_are_visible(self):
        self.make_application(Application.Status.SUBMITTED)
        self.assertEqual(len(self.client.get(reverse('applications:evaluation_list')).context['applications']), 0)

        application = Application.objects.get()
        url = reverse('applications:evaluation_detail', args = [application.pk])
        self.assertEqual(self.client.get(url).status_code, 404)

        application.status = Application.Status.UNDER_EVALUATION
        application.save()
        self.assertEqual(len(self.client.get(reverse('applications:evaluation_list')).context['applications']), 1)
        self.assertEqual(self.client.get(url).status_code, 200)

    def test_candidates_cannot_evaluate(self):
        application = self.make_application(Application.Status.UNDER_EVALUATION)
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(reverse('applications:evaluation_list')).status_code, 403)
        self.assertEqual(self.client.get(reverse('applications:evaluation_detail', args = [application.pk])).status_code, 403)

    def test_evaluator_scores_and_can_revise(self):
        application = self.make_application(Application.Status.UNDER_EVALUATION)
        url = reverse('applications:evaluation_detail', args = [application.pk])
        self.client.post(url, {'score': 70, 'comments': 'Good'})
        self.client.post(url, {'score': 80, 'comments': 'Better'})
        evaluation = Evaluation.objects.get()
        self.assertEqual((evaluation.score, evaluation.comments, evaluation.evaluator), (80, 'Better', self.evaluator))

    def test_score_and_comments_are_validated(self):
        application = self.make_application(Application.Status.UNDER_EVALUATION)
        url = reverse('applications:evaluation_detail', args = [application.pk])
        self.client.post(url, {'score': 101, 'comments': 'Too high'})
        self.client.post(url, {'score': 50, 'comments': ''})
        self.assertEqual(Evaluation.objects.count(), 0)

    def test_evaluator_cannot_evaluate_own_application(self):
        application = self.make_application(Application.Status.UNDER_EVALUATION)
        Application.objects.filter(pk = application.pk).update(candidate = self.evaluator)
        url = reverse('applications:evaluation_detail', args = [application.pk])
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_candidate_does_not_see_the_evaluations(self):
        application = self.make_application(Application.Status.UNDER_EVALUATION)
        Evaluation.objects.create(application = application, evaluator = self.evaluator, score = 77, comments = 'Secret note')
        self.client.force_login(self.candidate)
        response = self.client.get(reverse('applications:application_detail', args = [application.pk]))
        self.assertNotContains(response, 'Secret note')


class ManagementTests(BaseTestCase):

    def setUp(self):
        super().setUp()
        self.client.force_login(self.elke)

    def test_every_status_change_mails_the_candidate(self):
        application = self.make_application()
        url = reverse('applications:manage_detail', args = [application.pk])
        for status in ('under_evaluation', 'approved', 'rejected', 'submitted'):
            self.client.post(url, {'status': status})
            application.refresh_from_db()
            self.assertEqual(application.status, status)
        self.assertEqual(len(mail.outbox), 4)
        self.assertEqual(mail.outbox[0].to, ['candidate@example.com'])
        self.assertIn('Σε αξιολόγηση', mail.outbox[0].subject)

    def test_saving_the_same_status_sends_nothing(self):
        application = self.make_application()
        self.client.post(reverse('applications:manage_detail', args = [application.pk]), {'status': 'submitted'})
        self.assertEqual(len(mail.outbox), 0)

    def test_status_change_survives_a_mail_failure(self):
        application = self.make_application()
        with mock.patch('applications.notifications.send_mail', side_effect = SMTPException):
            response = self.client.post(reverse('applications:manage_detail', args = [application.pk]), {'status': 'approved'}, follow = True)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'απέτυχε')
        application.refresh_from_db()
        self.assertEqual(application.status, Application.Status.APPROVED)

    def test_delete_removes_application_and_file(self):
        application = self.make_application()
        path = application.application_document.path
        self.assertEqual(self.client.get(reverse('applications:manage_delete', args = [application.pk])).status_code, 200)
        self.client.post(reverse('applications:manage_delete', args = [application.pk]))
        self.assertEqual(Application.objects.count(), 0)
        self.assertFalse(os.path.exists(path))
        self.assertTrue(StudyCertificate.objects.filter(pk = self.study.pk).exists())

    def test_list_filters_and_shows_average(self):
        application = self.make_application(Application.Status.UNDER_EVALUATION)
        Evaluation.objects.create(application = application, evaluator = self.evaluator, score = 70, comments = 'x')
        Evaluation.objects.create(application = application, evaluator = self.elke, score = 80, comments = 'y')

        response = self.client.get(reverse('applications:manage_list'), {'status': 'under_evaluation'})
        self.assertEqual(response.context['applications'][0].average_score, 75)
        response = self.client.get(reverse('applications:manage_list'), {'status': 'approved'})
        self.assertEqual(len(response.context['applications']), 0)

    def test_non_elke_users_are_refused(self):
        application = self.make_application()
        for user in (self.candidate, self.evaluator):
            self.client.force_login(user)
            for name in ('manage_detail', 'manage_delete'):
                self.assertEqual(self.client.get(reverse('applications:' + name, args = [application.pk])).status_code, 403)
            self.assertEqual(self.client.post(reverse('applications:manage_delete', args = [application.pk])).status_code, 403)
            self.assertEqual(self.client.post(reverse('applications:manage_detail', args = [application.pk]), {'status': 'approved'}).status_code, 403)
        application.refresh_from_db()
        self.assertEqual(application.status, Application.Status.SUBMITTED)

    def test_home_depends_on_role(self):
        expected = [(self.elke, 'manage_list'), (self.evaluator, 'evaluation_list'), (self.candidate, 'my_applications')]
        for user, name in expected:
            self.client.force_login(user)
            response = self.client.get(reverse('applications:home'))
            self.assertRedirects(response, reverse('applications:' + name), fetch_redirect_response = False)
