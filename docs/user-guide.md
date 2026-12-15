# User Guide

How to use the Civic Case Management app. Go to the section for your role:

- [Citizen: report a problem](#citizen-report-a-problem)
- [Department team: receive alerts](#department-team-receive-alerts)
- [Super admin: manage department emails](#super-admin-manage-department-emails)
- [Demo presenter: show the app](#demo-presenter-show-the-app)

Open the app with the link your administrator gave you. On the computer running the app, it is <http://localhost:4000>.

---

## Citizen: report a problem

You do not need an account.

### Report with a photo or video

Use this when the picture shows the problem clearly.

1. Open **AI Photo Scan**.
2. Upload a photo or video, or take a photo with your camera.
3. Set the location. Use the GPS button, or choose the ward and enter the latitude and longitude.
4. Press the scan button: **Trigger AI Vision & Register Grievance** on a computer, **Scan & Register Complaint** on a phone.

The app shows the problem it found, its severity from 1 to 10, and the department responsible. The complaint is registered automatically.

- **Photos:** up to 9 MB each.
- **Several photos:** you can add up to 10 at once. Each photo that shows a problem becomes its own complaint.
- **Videos:** there is no size limit, but long videos take several minutes to check.

### Report with a description

Use this when you want to explain the problem, or have no photo.

1. Open **File a Complaint**.
2. Enter a title and describe the problem. Say if anyone is at risk.
3. Add a photo or video if you have one.
4. Press **Use my current location (GPS)**, or type an address or landmark.
5. Press **Submit Complaint**.

### Follow your complaint

Open **Complaints & Departments**. You can search by title, ward, issue or ticket ID, and filter by department or status. New complaints appear within about 20 seconds.

| Status | Meaning |
|---|---|
| In progress | Registered |
| Requires dispatch | Serious or an emergency, needs urgent action |
| Duplicate | The same department already has an open complaint within 50 metres |

### What the AI can recognise

| Problem | Department |
|---|---|
| Potholes and road damage | Roads & Infrastructure |
| Garbage and litter | Solid Waste & Sanitation |
| Flooding and waterlogging | Water Drainage |
| Open manholes | Sewerage & Drainage |
| Pipeline bursts | Water Supply |
| Fire and smoke | Fire Department |
| Traffic jams | Traffic Control |

For streetlights, traffic signals and anything else, use **File a Complaint** and describe the problem.

> **In an emergency, call the emergency services first.** Do not rely on this app to get urgent help.

---

## Department team: receive alerts

You do not need an account. The super admin registers your department's email address, and alerts arrive there.

### When you get an email

You get one for each new complaint assigned to your department, at any severity. Duplicates, and photos where no problem was found, do not send an email.

Each email contains:

- the case ID and title
- the ward, and a map link to the location
- the priority score out of 10
- the photo or video, if one was sent

### What to do

1. Open the photo and check that the problem is real. The AI can make mistakes.
2. Open the map link to find the place.
3. Handle the highest priority scores first.
4. To see all your department's complaints, open **Complaints & Departments** in the app and choose your department.

### If emails do not arrive

1. Look in the **Spam** folder. If the email is there, mark it **Not spam** and add the sender to your contacts.
2. Ask the super admin to check that your address is registered and **Active**, and to press **Send test**.

---

## Super admin: manage department emails

### Log in

Open `/login/superadmin` at the end of the app address, for example <http://localhost:4000/login/superadmin>. After login, **Department Emails** opens.

### Register an address

1. Choose the department.
2. Enter its email address, and a contact name if you want one.
3. Press **Register Email**.
4. Press **Send test** and ask the department to confirm that it arrived.

You can register more than one address for a department. All active addresses receive the alerts.

### Change an address

| To do this | Press |
|---|---|
| Stop alerts for a while | **Active**. It changes to **Paused** |
| Start alerts again | **Paused** |
| Delete the address | **Remove** |

A department marked **No email registered** receives no alerts, not even for emergencies. Register at least one address for every department.

---

## Demo presenter: show the app

**Demo scans are real.** They register complaints and email the departments. Tell the people who receive the emails before you start.

### Before the demo

1. Check that every department you will show has an active email address.
2. Run one scan. The first one is slow because the AI models are loading.

### Show a photo

1. Open **AI Photo Scan** and find **Demo Samples**. On a phone, tap a problem type to see its 3 photos.
2. Choose a photo. The app sets a random test location in Pune.
3. Press the scan button.
4. Open **Complaints & Departments** to show the new complaint, then show the email in the department's inbox.

### Show the dashcam video

1. Choose **Dashcam Video** in **Demo Samples** and press the scan button. The check takes about 40 seconds.
2. Show the report: the route on the map, the hazards found, and where they are.
3. Press **Download PDF** or **CSV** to save it.

In the report, **Confirmed** means the hazard was seen clearly enough to count. **Needs review** means a person should check it.

The map location works only for dashcams that print GPS coordinates on the picture in the same style as the sample video.

---

## Common problems

| Problem | What to do |
|---|---|
| "Photos must be 9 MB or smaller" | Choose a smaller photo |
| The AI found the wrong problem, or none | Take a closer, clearer photo in good light, or use **File a Complaint** and describe it |
| The complaint is marked **Duplicate** | The department already has an open complaint at that place, so no new email is sent |
| A large video was registered but no email arrived | Videos over about 18 MB are too big to email. Open the complaint in **Complaints & Departments** |
| A dashcam video reports flooding on a dry road | Reflections on the windscreen can cause this. Check the snapshot in the report |
| The old page still shows after an update | Press Ctrl+Shift+R to refresh |
| The app does not open | Ask the administrator to check that it is running |
