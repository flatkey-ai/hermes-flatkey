# Flatkey for Hermes Agent

[Flatkey](https://flatkey.ai/?utm_source=hermes&utm_medium=plugin&utm_campaign=own_hermes) is an AI infrastructure platform with one API key for AI models and tools: images (Nano Banana 3, GPT Image 2.6), video (Seedance 2.5, Kling 4.0, Wan 3.0) and text (Gemini, DeepSeek, Qwen, Kimi, GLM).

This plugin adds Flatkey to [Hermes Agent](https://github.com/NousResearch/hermes-agent) as a model
provider: it runs Hermes on the chat models of your key, over the OpenAI-compatible endpoint
`https://router.flatkey.ai/v1`. There is no subscription. You pay for the tokens you use.

Written and maintained by Flatkey, and listed in the official
[Hermes marketplace](https://hermesagent.com/marketplace/flatkey).

This repository holds a second package, for pictures and videos. Each of the two works alone:

| Package | What it does | Install |
|---|---|---|
| `flatkey` (this page) | Runs Hermes on Flatkey's chat models | `hermes plugins install flatkey` |
| [`flatkey-media`](media) | Makes pictures (Nano Banana 3, GPT Image, Seedream) and short videos (Seedance, Kling, Wan) from a chat, with a sign-in in the browser | `hermes plugins install flatkey-ai/hermes-flatkey/media --enable` |

## Install

```bash
hermes plugins install flatkey
```

## Set up

**With a sign-in.** In Hermes Desktop choose **Sign in with Flatkey** in the list of providers. In a
terminal run `hermes auth add flatkey`. Your browser opens Flatkey: sign in or create an account and
approve the code that Hermes shows. Flatkey then makes a key for Hermes (named "Flatkey CLI" in your
account), and Hermes stores it.

**With a key.** Sign up or sign in at
[console.flatkey.ai](https://console.flatkey.ai/sign-up?redirect=/keys&utm_source=hermes&utm_medium=plugin&utm_campaign=own_hermes),
open **API Keys** and choose **Create API Key**. Keys start with `sk-`. Then:

```bash
hermes config set FLATKEY_API_KEY sk-your-key
```

**Start.**

```bash
hermes --provider flatkey --model deepseek-v4-1-flash-1214
```

To keep it as the default, run `hermes model` and pick **Flatkey**. In a chat, change the model
with `/model glm-5.4`, or type `/model` and choose.

An account needs a balance. You can pay by card, by Pix in Brazil and by UPI in India.

For pictures and videos from the same account, add [`flatkey-media`](media). It has its own sign-in.

## Models

The picker shows the chat models your key can use, read live from `GET /v1/models`. For these the
plugin also knows the context window, whether they read pictures, and their reasoning levels:

| Model | Context | Pictures | Reasoning levels | Can stop thinking |
|---|---:|---|---|---|
| `deepseek-v4-1-flash-1214` (default for background tasks) | 1M | yes | low, medium, high, max | yes |
| `deepseek-v4-1-flash-1017`, `deepseek-v4-1-flash` | 1M | yes | low, medium, high, max | yes |
| `deepseek-v4-flash`, `deepseek-v4-pro` | 1M | no | low, medium, high, max | yes |
| `deepseek-v4.1-1214-uncensored` | 1M | yes | low, medium, high, max | yes |
| `glm-5.4`, `glm-5.3-flashx` | 1M | yes | low, high, max | no |
| `glm-5.3` | 1M | no | low, high, max | no |
| `glm-5.2` | 1M | no | high, max | yes |
| `kimi-k3.1-pro`, `kimi-k3` | 1M | yes | low, high, max | no |
| `qwen4-max` | 1M | yes | low, high, xhigh | yes |
| `qwen3.8-max`, `qwen3.8-flash` | 1M | yes | low, medium, xhigh | yes |
| `qwen3.7-flash` | 1M | yes | none | yes |
| `MiniMax-M4`, `MiniMax-M3.1-Flash` | 1M | yes | low, medium, high, xhigh, max | no |

`deepseek-v4.1-1214-uncensored` is a separate model with fewer refusals. Prices per model are on
[flatkey.ai/models](https://flatkey.ai/models?utm_source=hermes&utm_medium=plugin&utm_campaign=own_hermes).

If you ask for a level a model does not have, the plugin sends the next weaker one. A model that
always thinks gets its lowest level when you turn reasoning off.

## What it does and where your data goes

- Registers one model provider when Hermes starts. No tools, hooks, middleware, commands,
  background work, file access or telemetry, and it does not update itself.
- Hermes sends your conversation, tool definitions, tool results and attached pictures to
  `https://router.flatkey.ai/v1`, signed with your key, and the calls use up your prepaid balance.
- The plugin reads `GET /v1/models` through Hermes' own function for it.
- Only when you start the sign-in, it asks `https://console.flatkey.ai/api/cli/device_authorizations`
  for a code and then whether you have approved it. It sends the name "Hermes Agent", the plugin's
  version and a random id, nothing about your computer.
- The key from the sign-in is kept in Hermes' own credential store. A new sign-in replaces that key in
  Hermes and leaves a key you pasted alone. Disconnecting removes it from Hermes; to end the key
  itself, delete it under **API Keys** in your Flatkey account.
- Background tasks such as context compression use `deepseek-v4-1-flash-1214` unless you choose
  another model for them.
- `FLATKEY_BASE_URL` changes the endpoint, for example for a proxy of your own.

What Flatkey stores is written in its [privacy policy](https://flatkey.ai/privacy).

## Tests

```bash
python3 -m unittest discover -s tests
```

Offline, with the Python standard library only. The model table was checked on the live endpoint on
2026-12-23.

## Help

[docs.flatkey.ai](https://docs.flatkey.ai) or support@flatkey.ai
