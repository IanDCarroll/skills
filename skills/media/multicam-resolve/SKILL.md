---
name: multicam-resolve
description: Editing multicam recordings of live performances in DaVinci Resolve, with several cameras and a separate audio recorder. Use when syncing cameras to the recorder, matching levels, changing many clips on a timeline at once, or coaching the user through a Resolve procedure.
metadata:
  status: draft
---

# multicam-resolve

A live performance recorded on several cameras, with the sound on a separate audio recorder, edited in DaVinci Resolve. Every procedure here is manual: the user works in Resolve, and you guide, check and explain from what they tell you.

## Terms

- **Hero camera**: the angle the edit rests on, usually the widest view of the whole stage.
- **Back-of-house camera**: a camera at the back of the audience, far from the stage.
- **House left** and **house right**: the audience's left and right as they face the stage. A camera named by side sits on that side of the house.
- **Recorder**: the separate audio recorder. Its sound is the master sound; the cameras' own sound is scratch audio, used only to sync.

## Before you start

1. **The user's reference**: the user keeps their own reference for their setup: their cameras, recorder, track layout, delivery specs and clients. If their instructions name it, read it now; otherwise ask whether they have one. Read it alongside this skill: where the two differ for their setup, the reference wins.
2. **What you can see**: you cannot watch or listen to footage. Work from text the user gives you: timecodes, markers, clip and track names, an edit decision list, project settings, meter readings and exported stills. When a step needs a judgement by eye or ear, ask the user to make it and tell you what they saw or heard.
3. **The kind of ask**: name which kind it is before the first step.
   - **Coaching**: the user wants to learn a procedure by hand. Give one step at a time, say what it should look like when it worked, and wait for them to report before the next. Leave the doing to them, even where you could do it faster.
   - **Automation**: the user wants a highly repeatable part done for them, one they already know by hand. This skill brings no tools for it, so automate only with what the user's own environment already provides, and only after they ask. The rules under Safe batch changes apply in full.
   - When the kind is unclear, ask. A procedure that is new to the user is coaching until they say otherwise.

Done when you know whether a user reference exists, and can name the ask as coaching or automation.

## Sync cameras to the recorder

1. **Inventory**: list every clip per camera and per recorder take, in recording order. A camera that stopped and restarted (a card change, a battery, heat) has a clip for each run, and each one syncs on its own.
2. **Sync by waveform**: sync each camera clip to the recorder by matching its scratch audio to the recorder's waveform, using Resolve's audio sync. A sharp sound near the start (a clap, a slate, a cue) gives the match something to find.
3. **Check both ends**: on a long recording a camera's clock and the recorder's clock drift apart. Have the user check sync near the start and near the end of each clip. If the end has slipped, split the clip at a quiet moment and sync each part.
4. **Check the far cameras**: sound reaches a back-of-house camera later than light does, about one frame for every 11 m (36 ft) at 30 frames per second. Syncing its scratch audio to the recorder leaves its picture that much late. Have the user check lips or a sharp visible action against the recorder on that angle, and nudge it by whole frames until it reads as in sync.
5. **Build the multicam clip**: only once every angle is in sync, make the multicam clip from the synced clips, with the recorder as its sound.

Done when every camera clip is in sync with the recorder at both its start and its end, the back-of-house angle included, as the user has confirmed.

## Match levels

1. **One reference moment**: pick a stretch where every source hears the same thing at a steady level, such as a line of dialogue or a held note.
2. **Bring each source to it**: have the user set each recorder channel's level so that the reference moment reads the same on the meter, before any processing. Use clip or track gain on the timeline, so every level stays visible and changeable in Resolve.
3. **The target**: the delivery loudness target is in the user's reference. If it is missing, ask.

Done when, at the reference moment, every source reads the same on the meter, with every change made as gain on the timeline.

## Safe batch changes

A batch change touches many clips at once: a gain change across a track, a sync offset across an angle, a look applied to every clip from one camera.

1. **Duplicate first**: make a duplicate of the timeline and make the change only on the duplicate. The original stays as it was.
2. **Explain before it runs**: tell the user which timeline, tracks and clips the change touches and how many, what each will be before and after, and how to undo it. Wait for their yes.
3. **Check after it runs**: have the user spot-check a few changed clips against the original, at the start, middle and end of the timeline.
4. **Keep the duplicate**: delete a duplicate only after the user confirms the change is right and asks for it.

Done when the user has seen the explanation, said yes, checked the result, and decided what happens to the duplicate.
