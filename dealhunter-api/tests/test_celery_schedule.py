"""Verify periodic Celery tasks are registered at the intended local times."""

import unittest

from api.tasks.celery_app import celery_app


class CeleryScheduleTests(unittest.TestCase):
    def test_schedule_enqueues_two_daily_syncs_and_daily_expiry_scan(self):
        schedules = celery_app.conf.beat_schedule

        self.assertEqual(
            schedules["accesstrade-sync-morning"]["schedule"].hour,
            {8},
        )
        self.assertEqual(
            schedules["accesstrade-sync-evening"]["schedule"].hour,
            {20},
        )
        self.assertEqual(
            schedules["expire-vouchers-daily"]["schedule"].hour,
            {0},
        )
        self.assertEqual(
            schedules["expire-vouchers-daily"]["schedule"].minute,
            {15},
        )
        self.assertEqual(celery_app.conf.timezone, "Asia/Ho_Chi_Minh")


if __name__ == "__main__":
    unittest.main()
