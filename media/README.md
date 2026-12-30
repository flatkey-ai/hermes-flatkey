# Flatkey pictures and videos for Hermes Agent

Make pictures, change pictures and make short videos from a Hermes chat. The models: Nano Banana 3,
GPT Image and Seedream for pictures, Seedance, Kling, Wan, HappyWan and MiniMax H3 for videos.

[Flatkey](https://flatkey.ai/?utm_source=hermes&utm_medium=plugin&utm_campaign=own_hermesmedia) is
an AI infrastructure platform, and one account covers all of these models. There is no
subscription: you pay for each picture or clip from a prepaid balance, and a failed video is
refunded.

![A black water bottle on a wet stone, the camera moves slowly closer](https://raw.githubusercontent.com/flatkey-ai/flatkey-mcp/98697af12ec826255e4a0af9c4891d6a8701f111/docs/bottle.webp)

*A 5-second clip we made through this server with `seedance-2.0-mini`, from one picture.*

The package connects Hermes to Flatkey's hosted MCP server and adds one skill,
`flatkey-media:pictures-and-videos`, which looks up the price and asks you before it makes
anything. It holds settings and text only, no code.

Written and maintained by Flatkey.

## Install

You need Hermes 1.0.6 or later.

```bash
hermes plugins install flatkey-ai/hermes-flatkey/media --enable
hermes mcp login flatkey
```

The second command opens your browser. Sign in to Flatkey or create an account, and click
**Allow**. There is no key to copy. A new account needs credit before the first picture: add it in
the [wallet](https://console.flatkey.ai/wallet). Then start a new Hermes session.

## Try it

> Check my Flatkey balance, then plan a wide picture for a blog post about winter cycling. Tell me
> the price before you make it.

> Make a 5-second draft clip of a paper boat on a rainy street. Name the model and the price first.

> Take the bottle from this picture and show it on a wooden table in morning light. Keep the label
> as it is: https://example.com/bottle.jpg

Pictures and clips you want to work from need a public https link. The hosted server can't read
files on your computer.

## Before you install

- **Data.** Your prompts, your settings and the links you pass go to `console.flatkey.ai` and from
  there to the service that runs the model. Flatkey's [privacy policy](https://flatkey.ai/privacy)
  and [terms](https://flatkey.ai/terms) apply.
- **Cost.** Every picture and clip is paid from your Flatkey balance, and a second try costs the
  same again. Prices per model are on
  [flatkey.ai/models](https://flatkey.ai/models?utm_source=hermes&utm_medium=plugin&utm_campaign=own_hermesmedia).
  Looking at the balance, the models or the state of a picture or clip is free.
- **Approval.** The package asks Hermes to treat the server as untrusted, so Hermes asks you to
  approve its tool calls. If you choose Session or Always, Hermes stops asking for that tool.
- **Limit.** When you sign in, Flatkey creates a key for Hermes and names it
  `Hermes Agent (MCP)`. On the [API Keys](https://console.flatkey.ai/keys) page you can give it a
  spending limit, or delete it to end the access.
- **Sign-in.** Hermes stores your sign-in. The package contains no credentials, and it adds no
  telemetry, local program or background process.
- **Changes.** Flatkey serves the tools at runtime, so they can change without a new version of
  this package.

## More

- [Guide to the picture and video tools](https://docs.flatkey.ai/guides/flatkey-mcp)
- To run Hermes itself on Flatkey's chat models, install the
  [flatkey](https://github.com/flatkey-ai/hermes-flatkey) plugin. Each of the two works alone.
- Help: support@flatkey.ai

MIT license.
