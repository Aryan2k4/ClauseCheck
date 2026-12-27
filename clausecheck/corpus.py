"""Small fictional corpus. Every decision can be traced back to a row."""

from policies import RULES

EXTRA = [
    (
        "Library Guide",
        "Renewals",
        1,
        "Students may renew a library book once through the library portal. A book reserved by another reader cannot be renewed.",
    ),
    (
        "Library Guide",
        "Weekend hours",
        1,
        "On Saturdays the library opens at 10 AM and closes at 4 PM. The library is closed on Sundays.",
    ),
    (
        "Library Guide",
        "Study rooms",
        1,
        "Reserve group study rooms through the library portal. Each booking lasts at most two hours.",
    ),
    (
        "Equipment Guide",
        "Laptop loans",
        1,
        "Loan laptops must be returned within 7 days. Bring your student ID to the equipment desk to collect a laptop.",
    ),
    (
        "Equipment Guide",
        "Damage reports",
        2,
        "Report damage to borrowed equipment to the equipment desk within 24 hours. Include the equipment tag in your report.",
    ),
    (
        "Placement Handbook",
        "Attendance eligibility",
        3,
        "Students need at least 75% attendance to register for campus placements. Attendance is checked at the time of registration.",
    ),
    (
        "Placement Handbook",
        "Attendance eligibility",
        2,
        "Students need at least 70% attendance to register for campus placements.",
    ),
    (
        "Placement Handbook",
        "Interview cancellation",
        1,
        "Cancel a scheduled placement interview at least 48 hours in advance using the placement portal.",
    ),
    (
        "Placement Handbook",
        "Internship reports",
        1,
        "Submit the internship report as a PDF to the placement office within 10 days of finishing the internship.",
    ),
    (
        "Examination Rules",
        "Exam admission",
        1,
        "Bring a printed admit card and a valid student ID to enter an examination hall.",
    ),
    (
        "Examination Rules",
        "Revaluation",
        2,
        "Students can request revaluation of exam results within 7 days of publication. Submit the request on the examination portal.",
    ),
    (
        "Examination Rules",
        "Exam arrival",
        1,
        "Arrive at the examination hall 30 minutes before the exam starts.",
    ),
    (
        "Residential Handbook",
        "Visitor hours",
        1,
        "Hostel visitors are allowed between 5 PM and 7 PM on weekdays. All visitors must sign in at reception.",
    ),
    (
        "Residential Handbook",
        "Quiet hours",
        1,
        "Hostel quiet hours run from 10 PM to 6 AM every day.",
    ),
    (
        "Residential Handbook",
        "Maintenance requests",
        1,
        "Submit hostel repair requests through the housing portal with a room number and a description of the fault.",
    ),
    (
        "IT Services",
        "Wi-Fi access",
        1,
        "Connect to CampusNet using your campus email address and student password. Contact the IT help desk for Wi-Fi connection problems.",
    ),
    (
        "IT Services",
        "Password reset",
        1,
        "Use the account recovery link on the student portal to reset your password. The reset link expires after 15 minutes.",
    ),
    (
        "Student Services",
        "Replacement ID",
        1,
        "Request a replacement for a lost student ID at the student services desk. Bring a recent photograph.",
    ),
    (
        "Student Services",
        "Scholarship renewal",
        1,
        "To renew a merit scholarship, submit your latest grade report and renewal form by 15 August.",
    ),
    (
        "Student Services",
        "Bus passes",
        1,
        "Apply for a campus bus pass at the transport office. Bring a student ID and a passport-size photograph.",
    ),
]

SEED = RULES + [dict(source=s, section=h, version=v, text=t) for s, h, v, t in EXTRA]
