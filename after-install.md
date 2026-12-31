# Flatkey is installed

Sign in and try it. The first command gives you a link to approve in the browser:

```bash
hermes auth add flatkey
hermes --provider flatkey --model deepseek-v4-1-flash-1214
```

In Hermes Desktop, choose **Sign in with Flatkey** in the list of providers.

Do you have a key already? `hermes config set FLATKEY_API_KEY sk-your-key` works too. To make Flatkey
the default, run `hermes model` and pick **Flatkey**.

Pictures and videos (GPT Image, Nano Banana, Seedance, Kling) are a second package with the same key:

```bash
hermes plugins install flatkey-ai/hermes-flatkey/image-video --enable
```
