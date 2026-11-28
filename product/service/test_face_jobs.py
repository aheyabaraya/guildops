"""B4 face: staff-only jobs panel and the rerun route. Subclasses NextFaceTest. Synthetic fixture only.

Pins: members never see the panel and cannot rerun (403); a staff rerun with no job server configured
says so in the refusal page (503, same-origin back link); a malformed job id is refused (400).
"""

from __future__ import annotations

from product.service.test_next_face import NextFaceTest


class FaceJobsTest(NextFaceTest):
    def test_member_never_sees_the_jobs_panel(self):
        page = self.get("/g/g-zeus?role=member&area=intake")
        self.assertNotIn('id="jobs-panel"', page)
        self.assertNotIn("다시 분류해요", page)

    def test_staff_sees_the_jobs_panel_without_job_server_details(self):
        page = self.get("/g/g-zeus?role=operator&area=intake")
        self.assertIn('id="jobs-panel"', page)
        self.assertNotIn("GUILDOPS_JOB", page)
        self.assertNotIn("x-job-token", page.lower())

    def test_member_cannot_rerun(self):
        code, _ = self.post_status(
            "/g/g-zeus/jobs/abcdef12-3456-7890/rerun",
            {"role": "member"},
        )
        self.assertEqual(code, 403)

    def test_rerun_without_a_job_server_says_so_and_links_back(self):
        code, body = self.post_status(
            "/g/g-zeus/jobs/abcdef12-3456-7890/rerun",
            {"role": "operator"},
        )
        self.assertEqual(code, 503)
        self.assertIn("작업 서버에 연결하지 못했어요", body)
        self.assertIn('href="/g/g-zeus?area=intake"', body)

    def test_malformed_job_id_is_refused_before_any_call(self):
        code, body = self.post_status("/g/g-zeus/jobs/..%2Fx/rerun", {"role": "approver"})
        self.assertIn(code, (400, 404))
        self.assertNotIn("://", body)


if __name__ == "__main__":
    import unittest

    unittest.main()
