DRAFT — requires human review before use.

### 1. Summary
Dispatchers want to reassign a job by dragging it between technicians on the schedule board, replacing the current open-and-edit flow. This affects the web schedule board used by Dispatchers (and possibly Owners), and the technician mobile apps that display assigned jobs. Job assignment data and technician notifications are involved.

### 2. Readiness
Needs clarification before test planning — the request doesn't say whether dragging can also change the time, how technicians are notified, or how conflicts are handled.

### 3. Clarifying questions
1. Can dragging also change the job's date or time, or only the assigned technician?
   Why it matters: time changes add conflict and reminder scenarios to test.
2. How are the original and new technicians notified of the change?
   Why it matters: determines which mobile notifications and sync behavior need coverage.
3. What should happen if the new technician is already booked at that time?
   Why it matters: defines the expected behavior for the most common conflict case.
4. Which roles can reassign jobs this way — Dispatchers only, or Owners too?
   Why it matters: sets the permission cases to test.
5. Can jobs that are in progress or completed be dragged?
   Why it matters: reassigning an active job affects the technician in the field.

### 4. Risks
[FLOW] Two dispatchers move the same job at once — last write may silently win and confuse both.
[PLAT] Offline technicians keep seeing a job that was reassigned — they may arrive at a job that's no longer theirs.
[INTG] Reassignment may not update synced Google Calendar events — technicians' calendars show the wrong schedule.
[PERM] Drag-and-drop may bypass role checks that the edit form enforces — unauthorized reassignment.
[A11Y] Drag-and-drop has no keyboard or screen-reader alternative — dispatchers who can't use a mouse lose the feature.
[REGR] The existing edit-form reassignment must keep working — reports and habits depend on it.
[PERF] Large schedule boards may lag while dragging — slow feedback leads to misdrops.

### 5. Draft acceptance criteria
- Given a dispatcher on the schedule board, when they drag a job to another technician's row, then the job is assigned to that technician.
- Given a job is reassigned, when the change is saved, then the job no longer appears on the original technician's schedule.
- Pending: question 1 (date/time changes)
- Pending: question 2 (notifications)
- Pending: question 3 (booking conflicts)

### 6. Test strategy
- **Priority scenarios:** concurrent reassignment by two dispatchers (FLOW); reassignment while the original technician is offline (PLAT); keyboard-only reassignment (A11Y); role checks on drag actions (PERM).
- **Coverage notes:** Web schedule board in current Chrome, Safari, and Edge; iOS and Android technician apps; Dispatcher and Owner roles; accounts with large numbers of technicians and jobs; Google Calendar sync enabled and disabled.
- **Out of scope:** changing job duration by resizing on the board — not part of the request.

### 7. Release-readiness checklist
- [ ] Clarifying questions 1–5 answered and acceptance criteria updated
- [ ] Keyboard-accessible reassignment confirmed
- [ ] Concurrent-edit behavior defined and tested
- [ ] Offline technician behavior verified on iOS and Android
- [ ] Existing edit-form reassignment regression-tested
- [ ] Support team briefed on the new interaction

### 8. Assumptions
- Reassignment keeps the job's current date and time unless question 1 says otherwise.
- The schedule board is a web-only feature.
