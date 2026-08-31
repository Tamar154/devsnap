# DevSnap MVP

## Purpose

DevSnap helps developers capture thoughts while coding without stopping to type them or breaking their concentration. The user holds a keyboard shortcut, speaks naturally, releases the shortcut, and immediately returns to coding while the recording is processed in the background.

## Core flow

1. The user creates or selects a project.
2. The user holds a global keyboard shortcut and speaks.
3. Releasing the shortcut stops recording.
4. The audio is transcribed locally.
5. AI splits the transcript into clear, atomic notes.
6. Valid notes are saved automatically under the project that was active when recording began.
7. The user receives a clear success or failure notification.

## Each note contains

- **Content:** A concise, self-contained sentence.
- **Type:** Bug, edge case, idea, task, or question.
- **Priority:** High, medium, or low.
- **Status:** Active or completed.

## Required features

- Create, select, rename, and permanently delete projects.
- Prevent recording when no project is active.
- Hold a global shortcut to record and release it to stop.
- Show an unmistakable recording indicator.
- Process recordings without freezing the application or blocking the user from coding.
- Filter notes by type and completion status.
- Edit, complete, reactivate, and delete notes.
- Allow the user to change an AI-assigned type or priority.
- Display failures clearly; accepted recordings must never disappear silently.
- Keep all processing local and delete audio after transcription.

## MVP constraints

- Windows only.
- English only.
- Single local user.
- CPU-based local AI.
- Local database.
- No paid services.

## Not included

- Accounts or authentication.
- Cloud synchronization.
- macOS, Linux, mobile, or web support.
- IDE integration or automatic code context.
- Collaboration or sharing.
- Issue-tracker integrations.
- Continuous listening or live transcription.
- Automatic execution of notes or code changes.

## Done when

The MVP is complete when a user can work in VS Code, hold a shortcut, speak one or more programming thoughts, release it, continue coding immediately, and later find correctly structured and editable notes under the intended project—all without audio leaving the device or being retained.
