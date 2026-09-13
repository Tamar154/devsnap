# DevSnap MVP

## Purpose

DevSnap helps developers capture thoughts while coding without stopping to type them or breaking their concentration. The user holds a keyboard shortcut, speaks naturally, releases the shortcut, and immediately returns to coding while the recording is processed in the background.

## Core flow

1. The user creates or selects a project.
2. The user holds a global keyboard shortcut and speaks.
3. Releasing the shortcut stops recording.
4. The audio is transcribed locally using `faster-whisper`.
5. The temporary audio is deleted after local transcription.
6. The transcript text is sent to Groq.
7. AI splits the transcript into clear, atomic notes.
8. Valid notes are saved automatically under the project that was active when recording began.
9. If cloud extraction fails, the transcript is saved locally as unprocessed for later retry.
10. The user receives a clear success or failure notification.

## Each note contains

- **Content:** A concise, self-contained sentence.
- **Type:** Bug, edge case, idea, task, or question.
- **Priority:** High, medium, or low.
- **Status:** Active or completed.

## Required features

- Create, select, and rename projects.
- Permanently delete a project after typed confirmation.
- Prevent recording when no project is active and clearly explain why.
- Hold a global keyboard shortcut to record and release it to stop.
- Show an unmistakable recording indicator.
- Process recordings without freezing the application or blocking the user from coding.
- Notify the user before downloading the `small.en` speech-recognition model.
- Allow the user to provide their own Groq API key.
- Store the API key securely rather than in the notes database or application logs.
- Clearly explain that audio remains local while transcript text is sent to Groq.
- Filter notes by type and completion status.
- Edit, complete, reactivate, and delete notes.
- Allow the user to change an AI-assigned type or priority.
- Display failures clearly; an accepted recording must never disappear silently.
- Save transcripts locally as unprocessed when cloud extraction fails.
- Keep audio processing local and delete audio after transcription.

## MVP constraints

- Windows only.
- English only.
- Single local user.
- CPU-based local speech-to-text using `faster-whisper`.
- Cloud-based note extraction using Groq.
- Local database.
- User-provided Groq API key.
- Designed to operate within Groq's free tier without an application-owned paid service.
- Internet access is required for note extraction, but failed requests retain the transcript for later retry.

## Not included

- DevSnap accounts or authentication.
- Cloud synchronization.
- macOS, Linux, mobile, or web support.
- IDE integration or automatic code context.
- Collaboration or sharing.
- Issue-tracker integrations.
- Continuous listening or live transcription.
- Automatic execution of notes or code changes.
- Multiple cloud AI providers.
- Fully local note extraction.
- User-selectable speech-recognition models.

## Done when

The MVP is complete when a user can work in their preferred IDE or code editor, hold a shortcut, speak one or more programming thoughts, release it, continue coding immediately, and later find structured and editable notes under the intended project.

Audio must never leave the device or be retained after transcription. Users must be clearly informed that transcript text is sent to Groq. If Groq processing fails, the transcript must remain available locally for retry instead of being silently lost.
