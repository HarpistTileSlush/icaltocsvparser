import csv
import sqlite3
from pathlib import Path
from datetime import date, datetime, timedelta, timezone
import icalendar
import recurring_ical_events
import pytz

# ==========================================
#               CONFIGURATION
# ==========================================
INPUT_PATH = 'Calendar.sqlitedb'  # Can be .ics, .icbu, or .sqlitedb
CSV_FILE_PATH = 'availability.csv'

START_DATE = date(YYYY, MM, D)
END_DATE = date(YYYY, MM, D)
TIMEZONE_STR = 'Europe/London'
# ==========================================

def extract_calendar_from_sqlite(db_path):
    """Reads Apple's proprietary CoreData SQLite database and converts it to a standard calendar."""
    # Base date for all Apple CoreData timestamps (Jan 1, 2001 UTC)
    MAC_EPOCH = datetime(2001, 1, 1, tzinfo=timezone.utc)
    cal = icalendar.Calendar()
    
    try:
        conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        cursor = conn.cursor()
        
        # 1. Discover the schema: Apple uses different table names depending on macOS/iOS versions
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='ZCALENDARITEM'")
        has_zcalendaritem = cursor.fetchone() is not None
        
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='CalendarItem'")
        has_calendaritem = cursor.fetchone() is not None
        
        if has_zcalendaritem:
            # Traditional macOS CoreData Schema
            cursor.execute('''
                SELECT ZSTARTDATE, ZENDDATE, ZISALLDAY
                FROM ZCALENDARITEM 
                WHERE ZSTARTDATE IS NOT NULL
            ''')
            rows = cursor.fetchall()
            
        elif has_calendaritem:
            # iOS and newer macOS Schema
            cursor.execute("PRAGMA table_info(CalendarItem)")
            columns = [info[1].lower() for info in cursor.fetchall()]
            
            if 'is_all_day' in columns:
                allday_col = 'is_all_day'
            elif 'all_day' in columns:
                allday_col = 'all_day'
            else:
                allday_col = '0'
                
            cursor.execute(f'''
                SELECT start_date, end_date, {allday_col}
                FROM CalendarItem 
                WHERE start_date IS NOT NULL
            ''')
            rows = cursor.fetchall()
            
        else:
            cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
            tables = [r[0] for r in cursor.fetchall()]
            print(f"  Error: Event table not found in this version of Apple Calendar.")
            print(f"  Available tables: {', '.join(tables[:10])}...")
            return None
        
        events_extracted = 0
        for row in rows:
            start_val, end_val, allday_val = row
            
            if start_val is None:
                continue
                
            # Safely calculate dates bypassing Windows limitations
            try:
                start_dt = MAC_EPOCH + timedelta(seconds=float(start_val))
                if end_val is not None:
                    end_dt = MAC_EPOCH + timedelta(seconds=float(end_val))
                else:
                    end_dt = start_dt
            except (ValueError, TypeError, OverflowError):
                # Skip rows with hopelessly corrupted timestamps
                continue
                
            event = icalendar.Event()
            
            if allday_val: 
                event.add('dtstart', start_dt.date())
                event.add('dtend', end_dt.date() + timedelta(days=1))
            else:
                event.add('dtstart', start_dt)
                event.add('dtend', end_dt)
                
            cal.add_component(event)
            events_extracted += 1
            
        conn.close()
        print(f"  Successfully extracted {events_extracted} base events from SQLite database.")
        return cal
        
    except sqlite3.Error as e:
        print(f"  Could not read SQLite database structure. Error: {e}")
        return None

def get_calendars_from_path(input_path):
    calendars = []
    path_obj = Path(input_path)

    if not path_obj.exists():
        print(f"Error: Could not find '{input_path}'.")
        return calendars

    if path_obj.is_file() and path_obj.suffix.lower() == '.ics':
        with open(path_obj, 'r', encoding='utf-8') as f:
            calendars.append(icalendar.Calendar.from_ical(f.read()))
            print(f"Loaded single calendar file: {path_obj.name}")

    elif path_obj.is_file() and path_obj.suffix.lower() == '.sqlitedb':
        print(f"Reading Apple SQLite Database directly...")
        cal = extract_calendar_from_sqlite(path_obj)
        if cal: calendars.append(cal)

    elif path_obj.is_dir() or path_obj.suffix.lower() == '.icbu':
        print(f"Scanning .icbu archive folder...")
        ics_files = list(path_obj.rglob('*.ics'))
        db_files = list(path_obj.rglob('*.sqlitedb'))

        if ics_files:
            print(f"Found {len(ics_files)} .ics files inside the archive. Loading...")
            for ics in ics_files:
                try:
                    with open(ics, 'r', encoding='utf-8') as f:
                        calendars.append(icalendar.Calendar.from_ical(f.read()))
                except Exception as e:
                    print(f"  Skipped {ics.name} due to error: {e}")
        
        elif db_files:
            print(f"Found Apple SQLite database(s) inside archive. Extracting...")
            for db in db_files:
                if "Calendar.sqlitedb" in db.name:
                    cal = extract_calendar_from_sqlite(db)
                    if cal: calendars.append(cal)
        else:
            print(f"Error: No calendar data found inside {input_path}.")
    else:
        print("Please provide a valid .ics file, .sqlitedb file, or .icbu directory.")

    return calendars

def generate_availability_csv():
    local_tz = pytz.timezone(TIMEZONE_STR)
    calendars = get_calendars_from_path(INPUT_PATH)
    if not calendars:
        return

    delta = END_DATE - START_DATE
    all_dates = [START_DATE + timedelta(days=i) for i in range(delta.days + 1)]
    daily_events = {d: [] for d in all_dates}

    start_datetime = datetime.combine(START_DATE, datetime.min.time())
    end_datetime = datetime.combine(END_DATE, datetime.max.time())
    start_datetime = local_tz.localize(start_datetime)
    end_datetime = local_tz.localize(end_datetime)

    events = []
    for cal in calendars:
        events.extend(recurring_ical_events.of(cal).between(start_datetime, end_datetime))

    for event in events:
        start_prop = event.get('DTSTART')
        end_prop = event.get('DTEND')

        if not start_prop: continue

        start = start_prop.dt
        end = end_prop.dt if end_prop else start
        is_all_day = not isinstance(start, datetime)

        if isinstance(start, datetime):
            start = start.astimezone(local_tz) if start.tzinfo else local_tz.localize(start)
        if isinstance(end, datetime):
            end = end.astimezone(local_tz) if end.tzinfo else local_tz.localize(end)

        current_date = start if is_all_day else start.date()
        end_date_iter = end if is_all_day else end.date()

        end_date_inclusive = end_date_iter - timedelta(days=1) if is_all_day else end_date_iter

        temp_date = current_date
        while temp_date <= end_date_inclusive:
            if temp_date in daily_events: 
                if is_all_day:
                    daily_events[temp_date].append({'start_time': '', 'end_time': '', 'all_day': 'Yes'})
                else:
                    start_time_str = start.strftime('%H:%M') if temp_date == start.date() else "00:00"
                    end_time_str = end.strftime('%H:%M') if temp_date == end.date() else "23:59"
                    daily_events[temp_date].append({'start_time': start_time_str, 'end_time': end_time_str, 'all_day': ''})
            temp_date += timedelta(days=1)

    with open(CSV_FILE_PATH, 'w', newline='', encoding='utf-8') as csvfile:
        writer = csv.writer(csvfile)
        writer.writerow(['Day of the Month', 'Date', 'Unavailable From', 'Unavailable Until', 'Unavailable All Day'])

        for current_date in all_dates:
            events_today = daily_events[current_date]
            day_of_month = current_date.day
            formatted_date = current_date.strftime('%Y-%m-%d')

            if not events_today:
                writer.writerow([day_of_month, formatted_date, '', '', ''])
            else:
                events_today.sort(key=lambda x: x['start_time'] if x['start_time'] else '00:00')
                for ev in events_today:
                    writer.writerow([day_of_month, formatted_date, ev['start_time'], ev['end_time'], ev['all_day']])

    print(f"\nSuccess! Availability spreadsheet saved as '{CSV_FILE_PATH}'.")

if __name__ == "__main__":
    generate_availability_csv()