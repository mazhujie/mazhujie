from contextlib import redirect_stdout
import io
import unittest
from datetime import date, timedelta
from unittest.mock import call, patch
from render_contributions import fetch_calendar, parse_calendar, render, weeks_from_days


def fixture():
    start = date(2025, 11, 8)
    parts = ['<h2>1,201 contributions in the last year</h2>']
    for i in range(365):
        d = start+timedelta(days=i)
        count = 1200 if i == 0 else 1 if i == 364 else 0
        level = 4 if i == 0 else 1 if i == 364 else 0
        tip = f'{count:,} contributions on January 1st.' if count else 'No contributions on January 1st.'
        parts.extend([f'<td data-date="{d}" data-level="{level}" id="day-{i}"></td>',
                      f'<tool-tip for="day-{i}">{tip}</tool-tip>'])
    return ''.join(parts)


class CalendarTests(unittest.TestCase):
    def test_counts_and_date_alignment(self):
        data = parse_calendar(fixture(), 'mazhujie')
        self.assertEqual(data['total'], 1201)
        self.assertEqual(data['days'][0]['count'], 1200)
        self.assertEqual(data['days'][-1]['date'], '2026-11-07')
        weeks = weeks_from_days(data['days'])
        self.assertEqual(len(weeks[0]), 1)  # First date is Saturday, not Sunday.
        self.assertEqual(len(weeks[1]), 7)
        for mobile in (False, True):
            svg = render(data, mobile)
            self.assertEqual(svg.count('<title>202'), 365)
            self.assertIn('2025-11-08: 1200 contributions', svg)

    def test_missing_tooltip_fails_closed(self):
        bad = fixture().replace('<tool-tip for="day-0">1,200 contributions on January 1st.</tool-tip>', '')
        with self.assertRaises(ValueError):
            parse_calendar(bad, 'mazhujie')

    def test_wrong_total_fails_closed(self):
        with self.assertRaises(ValueError):
            parse_calendar(fixture().replace('1,201 contributions in the last year', '999 contributions in the last year'), 'mazhujie')

    def test_missing_date_fails_closed(self):
        bad = fixture().replace('data-date="2025-11-09"', 'data-date="2025-11-10"')
        with self.assertRaises(ValueError):
            parse_calendar(bad, 'mazhujie')


class CalendarFetchTests(unittest.TestCase):
    @patch('render_contributions.time.sleep')
    @patch('render_contributions.urllib.request.urlopen')
    def test_refetches_inconsistent_total_and_recovers(self, urlopen, sleep):
        good = fixture().encode()
        bad = good.replace(b'1,201 contributions in the last year', b'999 contributions in the last year')
        urlopen.return_value.__enter__.return_value.read.side_effect = [bad, good]
        with redirect_stdout(io.StringIO()) as output:
            data = fetch_calendar('mazhujie')
        self.assertEqual(data['total'], 1201)
        self.assertEqual(urlopen.call_count, 2)
        sleep.assert_called_once_with(1)
        for detail in ['header=999', 'daily=1201', '2025-11-08', '2026-11-07']:
            self.assertIn(detail, output.getvalue())

    @patch('render_contributions.time.sleep')
    @patch('render_contributions.urllib.request.urlopen')
    def test_persistent_inconsistent_total_still_fails(self, urlopen, sleep):
        bad = fixture().replace('1,201 contributions in the last year', '999 contributions in the last year')
        urlopen.return_value.__enter__.return_value.read.return_value = bad.encode()
        with redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(ValueError, 'header=999.*daily=1201.*2025-11-08.*2026-11-07'):
                fetch_calendar('mazhujie')
        self.assertEqual(urlopen.call_count, 3)
        self.assertEqual(sleep.call_args_list, [call(1), call(2)])

    @patch('render_contributions.time.sleep')
    @patch('render_contributions.urllib.request.urlopen')
    def test_missing_tooltip_fails_without_retrying(self, urlopen, sleep):
        bad = fixture().replace('<tool-tip for="day-0">1,200 contributions on January 1st.</tool-tip>', '')
        urlopen.return_value.__enter__.return_value.read.return_value = bad.encode()
        with self.assertRaisesRegex(ValueError, 'Missing or unexpected contribution tooltip'):
            fetch_calendar('mazhujie')
        self.assertEqual(urlopen.call_count, 1)
        sleep.assert_not_called()


if __name__ == '__main__':
    unittest.main()
