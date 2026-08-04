from datetime import date, datetime, timedelta
from flask import Flask, render_template, request, redirect, url_for, session

app = Flask(__name__)
app.secret_key = 'exam-timetable-secret-key'

DEFAULT_TIMES = [
    "6:00 AM - 7:00 AM",
    "7:00 AM - 8:00 AM",
    "8:00 AM - 9:00 AM",
    "9:00 AM - 10:00 AM",
    "10:00 AM - 11:00 AM",
    "11:00 AM - 12:00 PM",
    "12:00 PM - 1:00 PM",
    "1:00 PM - 2:00 PM",
    "2:00 PM - 3:00 PM",
    "3:00 PM - 4:00 PM"
]

ACTIVITIES = [
    "Study",
    "Revision",
    "Practice",
    "Assignment",
    "Group Study",
    "Relax",
    "Self Quiz",
    "Review"
]

LEVEL_PATTERNS = {
    'below-average': ['Revision', 'Practice', 'Review', 'Self Quiz'],
    'average': ['Study', 'Revision', 'Practice', 'Review'],
    'above-average': ['Study', 'Group Study', 'Review', 'Self Quiz']
}

MOTIVATION_TEXT = {
    'below-average': 'Keep going! Focus on weak topics today and take steady, confident steps forward.',
    'average': 'Balanced work wins. Mix review and practice to stay on top of every subject.',
    'above-average': 'Great progress! Challenge yourself with review and self-quizzes for higher mastery.'
}

saved_timetables = {}
progress_data = {}
saved_exams = {}


def schedule_requests(requests, day_start, day_end, duration, available_rooms=None, gap_days=1):
    """Schedule requests ensuring at most one exam per day and a gap of `gap_days` between exams.
    Each request: {'subject','date','preferred_range'(or None),'room'}. Returns list of scheduled entries.
    """
    def parse_time(tstr):
        for fmt in ('%H:%M', '%I:%M %p', '%I %p'):
            try:
                return datetime.strptime(tstr, fmt).time()
            except Exception:
                continue
        return None

    day_start_time = parse_time(day_start) or parse_time('09:00')
    duration = int(duration)

    # Sort requests by requested date then subject
    requests_sorted = sorted(requests, key=lambda r: (r['date'], r['subject']))

    scheduled = []
    occupancy = set()  # set of dates already occupied by an exam

    for req in requests_sorted:
        target_date = req['date']

        # find next available date that is not occupied and respects gap_days from previous scheduled exam
        while True:
            if target_date in occupancy:
                target_date = target_date + timedelta(days=1)
                continue

            # ensure gap from any scheduled exam before target_date
            conflict_gap = False
            for s in occupancy:
                if abs((target_date - s).days) <= gap_days - 1:
                    # too close, push forward
                    conflict_gap = True
                    break
            if conflict_gap:
                target_date = target_date + timedelta(days=1)
                continue
            break

        # Use preferred_range start if provided, otherwise use day_start_time
        if req.get('preferred_range'):
            ps, pe = req['preferred_range']
            ps_time = parse_time(ps)
            if ps_time:
                slot_start_dt = datetime.combine(target_date, ps_time)
            else:
                slot_start_dt = datetime.combine(target_date, day_start_time)
        else:
            slot_start_dt = datetime.combine(target_date, day_start_time)

        slot_end_dt = slot_start_dt + timedelta(minutes=duration)

        # room assignment and clash handling
        assigned_room = req.get('room', '') or ''
        conflict_flag = False
        if assigned_room:
            # check if any scheduled entry uses the same room at same date
            for s in scheduled:
                if s['exam_date'] == slot_start_dt.strftime('%Y-%m-%d') and s.get('room') == assigned_room:
                    # clash, try alternative
                    found = False
                    if available_rooms:
                        for alt in available_rooms:
                            if all(not (alt == o.get('room') and o['exam_date'] == slot_start_dt.strftime('%Y-%m-%d')) for o in scheduled):
                                assigned_room = alt
                                found = True
                                break
                    if not found:
                        conflict_flag = True
                    break

        scheduled.append({
            'subject': req['subject'],
            'exam_date': slot_start_dt.strftime('%Y-%m-%d'),
            'display_date': slot_start_dt.strftime('%d %b'),
            'start_time': slot_start_dt.strftime('%H:%M'),
            'end_time': slot_end_dt.strftime('%H:%M'),
            'room': assigned_room,
            'conflict': conflict_flag
        })

        occupancy.add(slot_start_dt.date())

    # Insert study gap entries between exams when there is at least one free day
    display = []
    scheduled_sorted = sorted(scheduled, key=lambda e: (e['exam_date'], e['start_time']))
    for i, entry in enumerate(scheduled_sorted):
        display.append(entry)
        if i + 1 < len(scheduled_sorted):
            cur_date = datetime.strptime(entry['exam_date'], '%Y-%m-%d').date()
            next_date = datetime.strptime(scheduled_sorted[i + 1]['exam_date'], '%Y-%m-%d').date()
            if (next_date - cur_date).days > 1:
                # insert a single study gap on the day after current
                gap_date = cur_date + timedelta(days=1)
                display.append({
                    'subject': 'Study Gap',
                    'exam_date': gap_date.strftime('%Y-%m-%d'),
                    'display_date': gap_date.strftime('%d %b'),
                    'start_time': '',
                    'end_time': '',
                    'room': '',
                    'conflict': False,
                    'is_gap': True
                })

    return display

@app.route('/')
def home():
    # Show the exam generator on the home page. Login remains available via the nav.
    return render_template('index.html')

@app.route('/login', methods=['POST'])
def login():
    username = request.form.get('username', '').strip()

    if not username:
        return render_template('login.html', error='Please enter your name to continue.')

    session['user'] = username
    return redirect(url_for('dashboard'))

@app.route('/dashboard')
def dashboard():
    user = session.get('user', '').strip()

    if not user:
        return redirect(url_for('home'))

    return render_template('dashboard.html', user=user)

def build_timetable(subjects, weak_subjects, hours, student_level='average', help_mode=False):
    weak_subjects_list = [subject for subject in weak_subjects if subject]
    levels = {'below-average', 'average', 'above-average'}
    student_level = student_level if student_level in levels else 'average'
    if student_level == 'below-average':
        help_mode = True

    pattern = LEVEL_PATTERNS.get(student_level, LEVEL_PATTERNS['average'])
    timetable = []
    weak_focus = []

    special_slots = {}
    if hours >= 4:
        special_slots[3] = ('Break', '')
    if hours >= 6:
        special_slots[5] = ('Lunch', '')
    if hours >= 8:
        special_slots[7] = ('Snack', '')
    if hours >= 10:
        special_slots[9] = ('Entertainment', '')

    study_index = 0
    for i in range(hours):
        time_slot = DEFAULT_TIMES[i]

        if i in special_slots:
            activity, subject = special_slots[i]
            timetable.append({
                'time': time_slot,
                'subject': subject,
                'activity': activity
            })
            continue

        if weak_subjects_list and ((student_level == 'below-average' and study_index % 2 == 0) or (help_mode and study_index % 3 == 0)):
            subject = weak_subjects_list[study_index % len(weak_subjects_list)]
        else:
            subject = subjects[study_index % len(subjects)] if subjects else ''

        activity = pattern[study_index % len(pattern)]
        if subject in weak_subjects_list and subject:
            weak_focus.append({
                'time': time_slot,
                'subject': subject,
                'activity': 'Weak Focus'
            })

        timetable.append({
            'time': time_slot,
            'subject': subject,
            'activity': activity
        })
        study_index += 1

    motivation = MOTIVATION_TEXT.get(student_level, MOTIVATION_TEXT['average'])
    return timetable, weak_focus, motivation


@app.route('/timetable', methods=['GET', 'POST'])
def timetable():
    user = session.get('user', 'Student').strip() or 'Student'
    if not session.get('user'):
        return redirect(url_for('home'))

    timetable = []
    weak_focus = []
    message = None
    subject_list = ''
    weak_subjects = ''
    help_mode = False
    hours = ''
    student_level = 'average'
    motivation = MOTIVATION_TEXT['average']

    if request.method == 'POST':
        subject_list = request.form.get('subjects', '').strip()
        weak_subjects = request.form.get('weak_subjects', '').strip()
        student_level = request.form.get('student_level', 'average')
        help_mode = request.form.get('help_mode') == 'on' or student_level == 'below-average'
        raw_hours = request.form.get('hours', '').strip()
        subjects = [subject.strip() for subject in subject_list.split(',') if subject.strip()]
        weak_subjects_list = [subject.strip() for subject in weak_subjects.split(',') if subject.strip()]

        if not subjects:
            message = 'Please enter at least one subject separated by commas.'
        else:
            try:
                hours = int(raw_hours)
            except ValueError:
                hours = 0

            if hours < 1:
                message = 'Enter a valid number of study sessions (at least 1).'
            elif hours > len(DEFAULT_TIMES):
                message = f'Maximum allowed sessions is {len(DEFAULT_TIMES)}. Showing the first {len(DEFAULT_TIMES)} sessions.'
                hours = len(DEFAULT_TIMES)

        if not message and subjects:
            timetable, weak_focus, motivation = build_timetable(subjects, weak_subjects_list, hours, student_level, help_mode)

            if help_mode and not weak_subjects_list:
                message = 'Help mode is on: add weak subjects to receive extra focus and support.'

    return render_template(
        'timetable.html',
        user=user,
        timetable=timetable,
        weak_focus=weak_focus,
        message=message,
        subject_list=subject_list,
        weak_subjects=weak_subjects,
        help_mode=help_mode,
        hours=hours,
        student_level=student_level,
        motivation=motivation
    )


@app.route('/save_timetable', methods=['POST'])
def save_timetable():
    user = session.get('user', 'Student').strip() or 'Student'
    if not session.get('user'):
        return redirect(url_for('home'))

    subject_list = request.form.get('subjects', '').strip()
    weak_subjects = request.form.get('weak_subjects', '').strip()
    student_level = request.form.get('student_level', 'average')
    help_mode = request.form.get('help_mode') == 'on' or student_level == 'below-average'
    raw_hours = request.form.get('hours', '').strip()
    subjects = [subject.strip() for subject in subject_list.split(',') if subject.strip()]
    weak_subjects_list = [subject.strip() for subject in weak_subjects.split(',') if subject.strip()]
    try:
        hours = int(raw_hours)
    except ValueError:
        hours = 0

    if not subjects:
        message = 'Cannot save: enter at least one subject.'
        timetable = []
        weak_focus = []
        motivation = MOTIVATION_TEXT.get(student_level, MOTIVATION_TEXT['average'])
    else:
        if hours < 1:
            hours = 1
        elif hours > len(DEFAULT_TIMES):
            hours = len(DEFAULT_TIMES)

        timetable, weak_focus, motivation = build_timetable(subjects, weak_subjects_list, hours, student_level, help_mode)

        saved_timetables.setdefault(user, []).append({
            'saved_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'subjects': subject_list,
            'weak_subjects': weak_subjects,
            'student_level': student_level,
            'help_mode': help_mode,
            'hours': hours,
            'entries': timetable
        })

        if weak_subjects_list:
            progress = progress_data.setdefault(user, {})
            for weak_subject in weak_subjects_list:
                progress[weak_subject] = progress.get(weak_subject, 0) + 1

        message = 'Timetable saved successfully.'

    return render_template(
        'timetable.html',
        user=user,
        timetable=timetable,
        weak_focus=weak_focus,
        message=message,
        subject_list=subject_list,
        weak_subjects=weak_subjects,
        help_mode=help_mode,
        hours=hours,
        student_level=student_level,
        motivation=motivation
    )

@app.route('/saved')
def saved():
    user = session.get('user', 'Student').strip() or 'Student'

    timetable_list = saved_timetables.get(user, [])
    exams_list = saved_exams.get(user, [])
    return render_template('saved.html', user=user, saved_timetables=timetable_list, saved_exams=exams_list)

@app.route('/progress')
def progress():
    user = session.get('user', 'Student').strip() or 'Student'
    if not session.get('user'):
        return redirect(url_for('home'))

    progress = progress_data.get(user, {})
    return render_template('progress.html', user=user, progress=progress)

@app.route('/weekly', methods=['GET', 'POST'])
def weekly():
    user = session.get('user', 'Student').strip() or 'Student'
    if not session.get('user'):
        return redirect(url_for('home'))

    schedule = []
    message = None
    subject_list = ''
    days = 5
    weak_subjects = ''

    if request.method == 'POST':
        subject_list = request.form.get('subjects', '').strip()
        weak_subjects = request.form.get('weak_subjects', '').strip()
        days = int(request.form.get('days', '5'))
        subjects = [subject.strip() for subject in subject_list.split(',') if subject.strip()]
        weak_subjects_list = [subject.strip() for subject in weak_subjects.split(',') if subject.strip()]

        if not subjects:
            message = 'Please enter at least one subject.'
        elif days < 1 or days > 7:
            message = 'Choose between 1 and 7 revision days.'
        else:
            days_of_week = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'][:days]
            schedule = []
            for i, day in enumerate(days_of_week):
                if weak_subjects_list and i % 2 == 0:
                    subject = weak_subjects_list[i % len(weak_subjects_list)]
                else:
                    subject = subjects[i % len(subjects)]
                schedule.append({'day': day, 'subject': subject, 'focus': 'Review & Practice' if subject in weak_subjects_list else 'Study'})

    return render_template('weekly.html', user=user, schedule=schedule, message=message, subject_list=subject_list, weak_subjects=weak_subjects, days=days)

@app.route('/support')
def support():
    user = session.get('user', 'Student').strip() or 'Student'
    if not session.get('user'):
        return redirect(url_for('home'))

    return render_template('support.html', user=user)

@app.route('/exam', methods=['GET', 'POST'])
def exam():
    user = session.get('user', 'Student').strip() or 'Student'

    exam_timetable = []
    message = None
    subject_list = ''
    date_list = ''
    preferred_times = ''
    rooms_list_text = ''
    day_start = '09:00'
    day_end = '17:00'
    slot_duration = 120

    if request.method == 'POST':
        subject_list = request.form.get('subjects', '').strip()
        date_list = request.form.get('exam_dates', '').strip()
        preferred_times = request.form.get('preferred_times', '').strip()
        rooms_list_text = request.form.get('rooms', '').strip()
        day_start = request.form.get('day_start', day_start).strip() or day_start
        day_end = request.form.get('day_end', day_end).strip() or day_end
        try:
            slot_duration = int(request.form.get('slot_duration', slot_duration))
        except ValueError:
            slot_duration = slot_duration
        subjects = [subject.strip() for subject in subject_list.split(',') if subject.strip()]
        dates = [date_value.strip() for date_value in date_list.split(',') if date_value.strip()]
        # per-exam preferred times like "09:00-11:00,13:00-15:00"
        preferred_times_list = [pt.strip() for pt in preferred_times.split(',') if pt.strip()]
        rooms = [r.strip() for r in rooms_list_text.split(',') if r.strip()]

        if not subjects or not dates:
            message = 'Please enter exam subjects and corresponding dates.'
        elif len(subjects) != len(dates):
            message = 'Make sure the number of subjects matches the number of exam dates.'
        else:
            # Build exam request objects
            requests = []
            for idx, (subject, exam_date) in enumerate(zip(subjects, dates)):
                try:
                    exam_day = datetime.strptime(exam_date, '%Y-%m-%d').date()
                except ValueError:
                    message = 'Dates must use the YYYY-MM-DD format.'
                    break

                preferred_range = None
                if idx < len(preferred_times_list):
                    try:
                        part = preferred_times_list[idx]
                        if '-' in part:
                            start_s, end_s = [p.strip() for p in part.split('-', 1)]
                            preferred_range = (start_s, end_s)
                    except Exception:
                        preferred_range = None

                room = rooms[idx] if idx < len(rooms) else ''

                requests.append({'subject': subject, 'date': exam_day, 'preferred_range': preferred_range, 'room': room})

            if not message:
                try:
                    gap_days = int(request.form.get('gap_days', 1))
                except Exception:
                    gap_days = 1
                exam_timetable = schedule_requests(requests, day_start, day_end, slot_duration, rooms, gap_days=gap_days)

    return render_template(
        'exam.html',
        user=user,
        exam_timetable=exam_timetable,
        message=message,
        subject_list=subject_list,
        date_list=date_list,
        preferred_times=preferred_times,
        rooms_list_text=rooms_list_text,
        day_start=day_start,
        day_end=day_end,
        slot_duration=slot_duration
    )


@app.route('/save_exam', methods=['POST'])
def save_exam():
    user = session.get('user', 'Student').strip() or 'Student'

    subject_list = request.form.get('subjects', '').strip()
    date_list = request.form.get('exam_dates', '').strip()
    preferred_times = request.form.get('preferred_times', '').strip()
    rooms_list_text = request.form.get('rooms', '').strip()
    day_start = request.form.get('day_start', '09:00').strip() or '09:00'
    day_end = request.form.get('day_end', '17:00').strip() or '17:00'
    try:
        slot_duration = int(request.form.get('slot_duration', 120))
    except ValueError:
        slot_duration = 120
    try:
        gap_days = int(request.form.get('gap_days', 1))
    except ValueError:
        gap_days = 1

    subjects = [s.strip() for s in subject_list.split(',') if s.strip()]
    dates = [d.strip() for d in date_list.split(',') if d.strip()]
    preferred_times_list = [pt.strip() for pt in preferred_times.split(',') if pt.strip()]
    rooms = [r.strip() for r in rooms_list_text.split(',') if r.strip()]

    if not subjects or not dates or len(subjects) != len(dates):
        message = 'Cannot save: provide matching subjects and dates.'
        return render_template('exam.html', user=user, message=message, subject_list=subject_list, date_list=date_list,
                               preferred_times=preferred_times, rooms_list_text=rooms_list_text, day_start=day_start,
                               day_end=day_end, slot_duration=slot_duration)

    requests_list = []
    for idx, (subject, exam_date) in enumerate(zip(subjects, dates)):
        try:
            exam_day = datetime.strptime(exam_date, '%Y-%m-%d').date()
        except ValueError:
            message = 'Dates must use the YYYY-MM-DD format.'
            return render_template('exam.html', user=user, message=message, subject_list=subject_list, date_list=date_list)

        preferred_range = None
        if idx < len(preferred_times_list):
            part = preferred_times_list[idx]
            if '-' in part:
                start_s, end_s = [p.strip() for p in part.split('-', 1)]
                preferred_range = (start_s, end_s)

        room = rooms[idx] if idx < len(rooms) else ''
        requests_list.append({'subject': subject, 'date': exam_day, 'preferred_range': preferred_range, 'room': room})

    scheduled = schedule_requests(requests_list, day_start, day_end, slot_duration, rooms, gap_days=gap_days)

    entry = {
        'saved_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'subjects': subject_list,
        'dates': date_list,
        'entries': scheduled
    }
    saved_exams.setdefault(user, []).append(entry)

    message = 'Exam schedule saved.'
    return render_template('saved.html', user=user, saved_timetables=saved_timetables.get(user, []), saved_exams=saved_exams.get(user, []), message=message)


@app.route('/export_exam/<user>/<int:idx>')
def export_exam(user, idx):
    user = user or session.get('user', 'Student')
    exams = saved_exams.get(user, [])
    if idx < 0 or idx >= len(exams):
        return 'Not found', 404
    import csv
    from io import StringIO
    si = StringIO()
    writer = csv.writer(si)
    writer.writerow(['Subject', 'Exam Date', 'Start', 'End', 'Room'])
    for row in exams[idx]['entries']:
        writer.writerow([row['subject'], row['exam_date'], row['start_time'], row['end_time'], row.get('room', '')])
    output = si.getvalue()
    return (output, 200, {
        'Content-Type': 'text/csv',
        'Content-Disposition': f'attachment; filename="exam_schedule_{idx}.csv"'
    })

@app.route('/logout')
def logout():
    session.pop('user', None)
    return redirect(url_for('home'))

if __name__ == '__main__':
    app.run(debug=True)
