# scenes/

One folder per video. Put your scenes in it (images and/or short clips, made with any
tool), plus **one** music file. They play in file-name order.

```
scenes/
  frozen-lake/
    01.png
    02.png
    03.mp4
    04.png
    music.mp3
```

Then: `python execution/assemble_slideshow.py --folder scenes/frozen-lake --preview 60`,
or just ask Claude: `/make-video frozen-lake`.

Everything in here except this README is ignored by git.
