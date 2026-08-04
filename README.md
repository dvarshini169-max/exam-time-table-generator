# Study & Exam Timetable Generator

A simple Flask web app that helps students create daily study timetables, plan exam revision, and save generated schedules.

## Features

- Student login page with name input and session support for each visitor
- Dashboard with links to:
  - Generate study timetable
  - Create exam timetable plan
  - View saved timetables
  - Progress tracker for weak subjects
  - Weekly revision planner
- Study timetable generator:
  - accepts subjects and number of sessions
  - supports extra help mode for below-average students
  - allows weak subjects to receive extra review and practice time
  - generates time slots, subject rotation, and activities
- Weekly planner:
  - builds a weekly study schedule across chosen days
  - repeats weak subjects for better focus
  - shows a balanced review plan for each day
- Exam timetable planner:
  - accepts subjects and exam dates
  - shows days remaining and study recommendations
- Save timetable feature for user-specific schedules
- Study support page for extra guidance and tips
- Responsive and modern UI styling

## Project Structure

- `app.py` - Flask application and route logic
- `templates/` - HTML templates for login, dashboard, timetable, exam planner, and saved timetables
- `static/style.css` - styling for all app pages

## Installation

1. Open a terminal in the project folder:
   - `c:\Users\VARSHINI D\exam time table generator`
2. Install Flask if you don't already have it:
   - `pip install Flask`

## Run the app

```bash
python app.py
```

Then open:

```bash
http://127.0.0.1:5000
```

## How to use

1. Enter your name on the login page and click `Login`
2. On the dashboard, choose:
   - `Generate Timetable`
   - `Exam Timetable`
   - `Weekly Planner`
   - `Progress Tracker`
   - `Saved Timetables`
3. Fill in subjects and session count, exam dates, or weekly planner details
4. Generate and save your schedule as needed

## Notes

- Exam dates must be entered in `YYYY-MM-DD` format
- The app displays helpful validation messages when input is missing or invalid
- Saved timetables are stored while the app is running

## Future improvements

- Persist saved timetables to a file or database
- Add user authentication with passwords
- Export schedules to PDF
- Add weekly or monthly timetable support
