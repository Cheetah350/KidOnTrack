<p align="center"><img src="docs/branding/kidontrack-logo.jpg" width="370" alt="KidOnTrack"></p>

<p align="center"><strong>English</strong> · <a href="README.fr.md">Français</a></p>

# “What’s left to do?”

Pack the school bag, fill the water bottle, find the swimming kit. With **KidOnTrack**, each child can see what comes next and tick things off independently. Parents can check in on the whole family from one screen.

**Free and open source · 34 languages · Family data stored at home**

> The first version, **v0.9RC1**, is still being tested. Please wait for testing to finish before relying on it for your family’s daily routine.

[**Set up KidOnTrack at home**](docs/INSTALL.md) · [Join my family](docs/INSTALL.md#add-a-device)

<p align="center">
  <a href="docs/screenshots/family/day-en.png"><img src="docs/screenshots/family/day-en.png" width="100%" alt="Alex sees the school bag first, then the rest of the day"></a>
</p>

<p align="center"><em>Alex has made the bed. Next up is packing the school bag.</em></p>

## One day, four ways to see it

Use the ages as a guide. In **Accounts**, choose **Edit** and select a **Day view**. You can switch at any time or keep the classic view. There’s no need to enter a date of birth.

<p align="center">
  <a href="docs/screenshots/family/age-5-7-en.png"><img src="docs/screenshots/family/age-5-7-en.png" width="23%" alt="A large picture of a school bag and a button to finish the task"></a>
  <a href="docs/screenshots/family/age-8-11-en.png"><img src="docs/screenshots/family/age-8-11-en.png" width="23%" alt="Numbered steps for getting ready"></a>
  <a href="docs/screenshots/family/age-12-15-en.png"><img src="docs/screenshots/family/age-12-15-en.png" width="23%" alt="A timeline grouped by time of day"></a>
  <a href="docs/screenshots/family/age-16-18-en.png"><img src="docs/screenshots/family/age-16-18-en.png" width="23%" alt="A compact schedule with times on the left"></a>
</p>

| Suggested age | What your child sees |
|---|---|
| **5–7** | A large picture and a clear button to finish the current task. |
| **8–11** | Numbered steps with a label on each task for morning, after school or evening. |
| **12–15** | A colour-coded timeline for mornings, after school and evenings. |
| **16–18** | A compact schedule with times in the first column. |

## Start with one morning

1. Open **Set up my family** on the dashboard or in **Settings**. Add your child’s account and choose a day view.
2. Keep the morning routine and add one task, such as *Pack my school bag*. You can add a checklist for the water bottle, pencil case and notebook.
3. Use **Devices** to [pair a tablet or revoke its access](docs/INSTALL.md#add-a-device). Look at the week together and adjust the routine after a few days.

<p align="center">
  <a href="docs/screenshots/family/guide-en.png"><img src="docs/screenshots/family/guide-en.png" width="48%" alt="Step two of the guide offers to add another home"></a>
  <a href="docs/screenshots/family/family-en.png"><img src="docs/screenshots/family/family-en.png" width="48%" alt="Family dashboard with tasks for Alex and Lou"></a>
</p>

<p align="center"><em>The setup guide and the parent dashboard. Select any picture to enlarge it.</em></p>

## A week together

Alex has maths on Monday and Lou has piano at 4 pm. See both children together to spot overlapping plans, or pick one name to focus on that child’s day.

<p align="center">
  <a href="docs/screenshots/family/week-en.png"><img src="docs/screenshots/family/week-en.png" width="100%" alt="School and activities for Alex and Lou in the same week"></a>
</p>

**School and activities.** Add lessons, homework and practice sessions. Allow time to get ready and travel. For a weekly swim, reuse the same packing list. Your child can open **Pack my bag** under **Next departure** and tick off each item. Children aged 5–7 can tap a picture of their water bottle or swimsuit to mark it as packed.

**Two homes.** Choose the first arrival and departure. Choose every week or every other week. Review the next three stays and tap **Save** on your home Wi-Fi.

**School holidays.** Choose the school’s country and, when needed, its region or school authority. Preview available dates and opt into weekly checks. Two Belgian calendars are also available without Internet access.

**Before you confirm.** When KidOnTrack asks for confirmation, review the details in the app. Tap **Cancel** to return to the form without losing your changes.

## On everyone’s phone

<p align="center">
  <a href="docs/screenshots/family/family-mobile-en.png"><img src="docs/screenshots/family/family-mobile-en.png" width="31%" alt="Both children on the parent’s phone"></a>
  <a href="docs/screenshots/family/focus-en.png"><img src="docs/screenshots/family/focus-en.png" width="31%" alt="Focus mode with one task to do"></a>
  <a href="docs/screenshots/family/night-en.png"><img src="docs/screenshots/family/night-en.png" width="31%" alt="The day in dark mode"></a>
</p>

<p align="center"><em>Parent view · Focus mode for one task at a time · Dark mode</em></p>

**Away from home**, a linked device that has already synced can show saved plans and keep completed tasks until it reconnects. Changing family settings requires a connection to your home server.

**Everyone can choose a language.** English, French, Dutch and German are the four main languages. Another 30 are in beta and some text may appear in English.

<details>
<summary>See sign-in, the classic view and offline mode</summary>

<p align="center">
  <a href="docs/screenshots/family/welcome-en.png"><img src="docs/screenshots/family/welcome-en.png" width="31%" alt="Language selection on the sign-in page"></a>
  <a href="docs/screenshots/family/age-default-en.png"><img src="docs/screenshots/family/age-default-en.png" width="31%" alt="Classic routine view"></a>
  <a href="docs/screenshots/family/offline-en.png"><img src="docs/screenshots/family/offline-en.png" width="31%" alt="The task list while disconnected"></a>
</p>

</details>

## Where would you like to start?

| [Windows PC](docs/INSTALL-WINDOWS.md#first-family-pc) | [Synology NAS](docs/INSTALL-SYNOLOGY.md#guided-installation-for-families) | [Linux or Raspberry Pi](docs/INSTALL-LINUX.md#english) |
|:---:|:---:|:---:|
| Host your family or join an existing home server | Use Package Center with help from the person managing your NAS | Start on this computer and share with phones later |

These guides cover installers currently in testing. [See how to create your first parent account](docs/INSTALL.md#create-a-parent-account).

## What you’ll need at home

- An always-on device to host KidOnTrack, such as a Windows PC, Synology or QNAP NAS, Linux computer with Docker, or 64-bit Raspberry Pi.
- For the Synology test package, a 64-bit Intel or AMD NAS with DSM 7. The package sets up HTTPS on the home network.
- A phone or tablet on the same Wi-Fi. The Android, iPhone and iPad apps under test use a QR code. A browser is a fallback after verifying the certificate.
- Once set up, daily routines work without Internet access.

[Installation guide](docs/INSTALL.md) · [Secure connection](docs/LOCAL-HTTPS.md) · [Gallery](docs/GALLERY.md#english) · [AGPL 3.0 licence](LICENSE)

<sub>Actual app screenshots with a fictional family. Testing on the target devices is still in progress.</sub>
