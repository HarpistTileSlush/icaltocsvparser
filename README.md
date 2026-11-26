# iCal to CSV Parser
A simple python script to take icalendar events and parse them into a csv showing which dates and times you are not available within a defined range of dates.

## Pre-requisites:

- You must have Python installed

## How to use:

0. Download the repository onto your device. 

1. Export availability from iCal on mac. You want to export the archive, rather than individual calendars. Do this by opening calendar > File > Export > Calendar Archive

2. Bring the icbu folder into this folder, or just the Calendar.sqlitedb is fine too

3. Open the .py file in a code editor and define your start and end dates for the parser on line 15 and 16. 

4. Change the timezone (line 17) if your calendar is in a different one than London.

5. Open Command Prompt and cd into the folder where you have saved this repo.

6. Execute the parser `python parse_calendar.py`

7. This will generate an `availability.csv` in the same folder as the script.

8. Verify the availability. Sometimes it gets the "Unavailable all day" section wrong. 
