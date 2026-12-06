"""Build the aggregate OSHA dashboard from a pinned Form 300A archive."""
from argparse import ArgumentParser
import csv
import hashlib
import html
import io
import json
from pathlib import Path
import re
import sqlite3
import sys
from tempfile import NamedTemporaryFile
from time import sleep
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent
SECTORS = {
    '21': ('21', 'Mining, quarrying, oil and gas'),
    '23': ('23', 'Construction'),
    **dict.fromkeys(('31', '32', '33'), ('31–33', 'Manufacturing')),
    **dict.fromkeys(('48', '49'), ('48–49', 'Transportation and warehousing')),
}
FIELDS = ('establishment_id', 'year_filing_for', 'naics_code', 'total_hours_worked',
          'total_dafw_cases', 'total_djtr_cases', 'total_other_cases', 'annual_average_employees')
AUDIT_KEYS = ('source_rows', 'outside_sectors', 'invalid_values', 'zero_hours',
              'zero_hours_cases', 'included', 'flagged_hours_rows')


def analyze(stream, year=2024):
    reader = csv.DictReader(stream)
    if not set(FIELDS).issubset(reader.fieldnames or ()):
        raise ValueError('Missing required Form 300A columns')
    audit = dict.fromkeys(AUDIT_KEYS, 0)
    ids = set()

    def records():
        for row in reader:
            audit['source_rows'] += 1
            if None in row or any(row[key] is None for key in FIELDS):
                raise ValueError(f'Malformed CSV row {reader.line_num}')
            key = row['establishment_id'].strip()
            if not key:
                raise ValueError('Missing establishment ID')
            if key in ids:
                raise ValueError('Duplicate establishment ID')
            ids.add(key)
            if row['year_filing_for'].strip() != str(year):
                raise ValueError('Unexpected filing year')
            naics = row['naics_code'].strip()
            sector = SECTORS.get(naics[:2])
            if not sector:
                audit['outside_sectors'] += 1
                continue
            numbers = [row[field].strip() for field in FIELDS[3:]]
            if not re.fullmatch(r'[0-9]{6}', naics) or any(
                re.fullmatch(r'[0-9]{1,12}', num) is None for num in numbers
            ):
                audit['invalid_values'] += 1
                continue
            hours, days_away, restricted, other, avg_employees = map(int, numbers)
            if hours == 0:
                audit['zero_hours'] += 1
                audit['zero_hours_cases'] += days_away + restricted + other
                continue
            # 2024 is a leap year. Equaling every hour in the year is also flagged.
            flagged = avg_employees == 0 or hours >= 24 * 366 * avg_employees
            audit['flagged_hours_rows' if flagged else 'included'] += 1
            yield (*sector, hours, days_away, restricted, other, int(flagged))

    with sqlite3.connect(':memory:') as db:
        db.row_factory = sqlite3.Row
        db.execute('''CREATE TABLE submissions (naics TEXT, sector TEXT, hours INTEGER,
                      days_away INTEGER, restricted INTEGER, other INTEGER, flagged INTEGER)''')
        db.executemany('INSERT INTO submissions VALUES (?, ?, ?, ?, ?, ?, ?)', records())
        rows = [dict(row) for row in db.execute((ROOT / 'benchmark.sql').read_text(encoding='utf-8'))]
    if (sum(row['establishments'] for row in rows) != audit['included'] or
            sum(row['raw_establishments'] - row['establishments'] for row in rows)
            != audit['flagged_hours_rows'] or
            sum(audit[k] for k in ('outside_sectors', 'invalid_values', 'zero_hours',
                                   'included', 'flagged_hours_rows'))
            != audit['source_rows']):
        raise ValueError('Source and analysis row counts do not reconcile')
    return rows, audit


def read_lock():
    return json.loads((ROOT / 'source.lock.json').read_text(encoding='utf-8'))


def verified(path, lock):
    if path.stat().st_size != lock['bytes']:
        return False
    with path.open('rb') as src:
        return hashlib.file_digest(src, 'sha256').hexdigest() == lock['sha256']


def acquire(cache, lock):
    cache.mkdir(parents=True, exist_ok=True)
    target = cache / lock['filename']
    if target.exists():
        if not verified(target, lock):
            raise ValueError(f'Pinned archive mismatch: {target}; move it aside before retrying')
        return target
    errors = []
    for address in (lock['url'], lock['archive_url']):
        for attempt in range(2):
            part = None
            try:
                req = Request(address, headers={'User-Agent': 'workplace-safety-benchmark/1.0',
                                                'Accept': 'application/zip,application/octet-stream,*/*'})
                with NamedTemporaryFile(dir=cache, suffix='.part', delete=False) as out:
                    part = Path(out.name)
                    with urlopen(req, timeout=20) as response:
                        remaining = lock['bytes']
                        while block := response.read(min(remaining + 1, 1024 * 1024)):
                            remaining -= len(block)
                            if remaining < 0:
                                raise ValueError('Download exceeds pinned byte size')
                            out.write(block)
                if not verified(part, lock):
                    raise ValueError('Downloaded bytes do not match the pinned archive')
                part.replace(target)
                return target
            except (URLError, OSError, ValueError) as exc:
                errors.append(f'{address}: {exc}')
                if isinstance(exc, ValueError) or (isinstance(exc, HTTPError) and
                        exc.code < 500 and exc.code not in (408, 429)):
                    break
                if attempt == 0:
                    sleep(1)
            finally:
                if part is not None:
                    part.unlink(missing_ok=True)
    raise ValueError('Could not verify source archive: ' + '; '.join(errors))


def write_outputs(output, rows, audit):
    output.mkdir(parents=True, exist_ok=True)
    if not rows:
        raise ValueError('No rows to render')
    with (output / 'sector_benchmark.csv').open('w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator='\n')
        writer.writeheader()
        for row in rows:
            rates = ('tcr', 'dart_rate', 'raw_tcr', 'raw_dart_rate')
            writer.writerow(dict(row, **{key: f'{row[key]:.6f}' for key in rates}))
    (output / 'audit.json').write_text(json.dumps(audit, indent=2) + '\n', encoding='utf-8', newline='\n')
    limit = max(1.0, max(row['tcr'] for row in rows))
    bars, table = [], []
    for row in rows:
        label, naics = html.escape(row['sector']), row['naics']
        tcr, dart = row['tcr'], row['dart_rate']
        bars.append(f'<div class="comparison"><h3>{label} <small>{naics}</small></h3>'
                    f'<div class="pair"><span>Nonfatal</span><div class="track" aria-hidden="true">'
                    f'<i style="width:{100*tcr/limit:.4f}%"></i></div><b>{tcr:.2f}</b></div>'
                    f'<div class="pair dart"><span>DART</span><div class="track" aria-hidden="true">'
                    f'<i style="width:{100*dart/limit:.4f}%"></i></div><b>{dart:.2f}</b></div></div>')
        table.append(f'<tr><th scope="row">{label}</th><td>{row["establishments"]:,}</td>'
                     f'<td>{row["hours_worked"]:,}</td><td>{row["cases"]:,}</td>'
                     f'<td>{row["dart_cases"]:,}</td><td>{tcr:.2f}</td><td>{dart:.2f}</td>'
                     f'<td>{row["raw_dart_rate"]:.2f}</td></tr>')
    page = (ROOT / 'dashboard.template.html').read_text(encoding='utf-8')
    for key, value in {'BARS': ''.join(bars), 'TABLE': ''.join(table),
                       'SITES': f"{audit['included']:,}", 'DROPPED': f"{audit['zero_hours']:,}",
                       'DROPPED_CASES': f"{audit['zero_hours_cases']:,}",
                       'FLAGGED': f"{audit['flagged_hours_rows']:,}",
                       'MFG_SHIFT': next((f'{row["raw_dart_rate"]:.3f} → {row["dart_rate"]:.2f}'
                                          for row in rows if row['naics'] == '31–33'), 'n/a'),
                       'TOP_SECTOR': html.escape(rows[0]['sector']),
                       'TOP_RATE': f"{rows[0]['dart_rate']:.2f}"}.items():
        page = page.replace(f'%%{key}%%', value)
    (output / 'dashboard.html').write_text(page, encoding='utf-8', newline='\n')


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--cache', type=Path, default=ROOT / '.cache')
    parser.add_argument('--out', type=Path, default=ROOT / 'results')
    args = parser.parse_args()
    lock = read_lock()
    try:
        archive = acquire(args.cache, lock)
        with ZipFile(archive) as zipped:
            if zipped.namelist() != [lock['member']]:
                raise ValueError('Archive member list changed')
            member = zipped.getinfo(lock['member'])
            if member.file_size != lock['member_bytes'] or member.file_size > 100_000_000:
                raise ValueError('Unexpected uncompressed archive size')
            with io.TextIOWrapper(zipped.open(member), encoding='utf-8-sig', newline='') as stream:
                rows, audit = analyze(stream, lock['year'])
        if audit['source_rows'] != lock['source_rows'] or len(rows) != 4:
            raise ValueError('Unexpected coverage or missing sector')
        write_outputs(args.out, rows, audit)
    except (OSError, ValueError) as exc:
        parser.exit(1, f'Build failed: {exc}\n')
    print(f"Built {len(rows)} sectors from {audit['included']:,} eligible submissions → {args.out}")
    return 0


if __name__ == '__main__':
    sys.exit(main())
