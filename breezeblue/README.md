# BreezeBlue TTS for Dify

Generate MP3 speech from text in a Dify app. Choose Breeze TTS 2.6 or Breeze TTS 2 for Chinese and English. Choose Breeze TTS 2 Multilingual for additional languages.

## Installation and configuration

The plugin runtime needs an outbound HTTPS connection to `api.breeze.blue` on port 443. Use a Breeze account with synthesis credits.

1. Install BreezeBlue from **Plugins**. For local development, use **Install from Local Package** on an isolated instance that accepts unsigned packages.
2. Open **Settings → Model Provider → BreezeBlue** and enter a [Breeze API key](https://docs.breezeblue.ai/quickstart). Validation reads the model catalog without synthesizing audio.
3. Set **Allowed voice IDs** to a comma-separated list of authorized IDs. The first is the fallback. Leaving this field empty shows public voices from the first 50 catalog entries. For automatic playback, pin your chosen IDs. Dify may fall back to the first voice when a saved choice leaves the public list.
4. Select a Breeze model as the workspace system TTS model. Enable text-to-speech in your app and choose a voice, and turn on automatic playback if desired.

## Usage

For example, select the multilingual model and set the output language code to `ja` for Japanese. A blank code leaves language selection to Breeze. The voice picker language does not override this setting. Settings apply to every request using these credentials. Leave speaking instructions blank unless you want a specific delivery. Write them in the input language. Optional speed (0.5–2) and volume (0.01–2) default to 1 on the service.

Dify may send a reply in several batches for automatic playback. The plugin splits inputs longer than 1,000 characters at sentence or word boundaries when possible and streams MP3 chunks in order. Each segment is a separate billable request. A failed stream may leave partial audio. Playback controls belong to the Dify client. Pause the current reply before sending a follow-up if you need immediate silence.

## Privacy and permissions

This model provider uses only TTS. It sends text and synthesis settings over HTTPS to `api.breeze.blue`. Use voices with permission. See [Privacy](PRIVACY.md) for retention, authorized voice use and abuse reporting.

## Support

Check [Breeze documentation](https://docs.breezeblue.ai/) or email [contact@breezeblue.ai](mailto:contact@breezeblue.ai). [Source repository](https://github.com/breezeblue-ai/dify-breezeblue).
