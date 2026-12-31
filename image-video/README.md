# Flatkey images and videos for Hermes Agent

Adds [Flatkey](https://flatkey.ai/?utm_source=hermes&utm_medium=plugin&utm_campaign=own_hermesmedia) to
Hermes' own **Image Generation** and **Video Generation** settings. Pick a model once, then ask for a
picture or a clip in any chat.

- **Images:** GPT Image 2.6, Nano Banana 3, Seedream 5.0, Grok Imagine and earlier versions
- **Videos:** Seedance 2.5, Kling 4.0, Wan 3.0, HappyWan, MiniMax H3 (also the uncensored ones), Magi 2, Grok Imagine

Written and maintained by Flatkey.

## Install

You need Hermes 1.1.0 or later.

```bash
hermes plugins install flatkey-ai/hermes-flatkey/image-video --enable
```

It uses the key you already have in Hermes: `FLATKEY_API_KEY`, or the one from **Sign in with
Flatkey**, which comes with the [`flatkey`](https://github.com/flatkey-ai/hermes-flatkey) plugin. Without
either, run `hermes config set FLATKEY_API_KEY sk-your-key`.

Then run `hermes tools`, open **Image Generation** or **Video Generation**, pick **Flatkey** and a
model, and start a new chat.

## Good to know

- **Cost.** Every picture and clip is paid from your prepaid balance, and Hermes does not ask first.
  Prices are on [flatkey.ai/models](https://flatkey.ai/models?utm_source=hermes&utm_medium=plugin&utm_campaign=own_hermesmedia).
  You can give the key a spending limit under [API Keys](https://console.flatkey.ai/keys).
- **No double orders.** A paid request is sent once and never repeated. An option the model does not
  have is refused before anything is ordered.
- **Videos take minutes.** The plugin waits up to 20 minutes and then names the task, which stays
  visible in your [task log](https://console.flatkey.ai/usage-logs/task).
- **Pictures as input.** Up to 5 for an image. For a video, a first frame (with or without a last
  one), or reference pictures. Some video models take only public https links, not files.
- **Defaults.** Nano Banana 3, and Seedance 2.0 Mini with 5 seconds in 720p.

## What it does and where your data goes

- Registers one image provider and one video provider. No tools, hooks, commands, background work or
  telemetry.
- Sends your prompt, settings and input pictures to `https://router.flatkey.ai`, signed with your key,
  and saves the result in Hermes' own folder for generated files.
- Reads `FLATKEY_API_KEY`. When it is not set, it asks Hermes' credential pool for the `flatkey` entry
  that the sign-in made, and for nothing else.
- `FLATKEY_BASE_URL` changes the endpoint.

Flatkey's [privacy policy](https://flatkey.ai/privacy) and [terms](https://flatkey.ai/terms) apply.

Help: support@flatkey.ai. MIT license.
