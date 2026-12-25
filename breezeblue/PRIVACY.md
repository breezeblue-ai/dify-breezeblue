# BreezeBlue TTS for Dify — Privacy Policy

This policy covers speech synthesis with voices already available to a Breeze account. Text can contain personal information. Generated speech can resemble an identifiable person. Only submit content that you are authorized to share with Breeze and with the operator of your Dify workspace.

## Data flow

The plugin makes HTTPS requests only to `api.breeze.blue`. It uses the workspace's Breeze API key in the `xi-api-key` header for authentication.

| Operation | Information sent to Breeze | Information returned to Dify |
| --- | --- | --- |
| Verify access and list models | Account credential | Available models and supported languages |
| List or check public voices | Account credential and page size or selected voice ID | Selected public voice names and identifiers |
| Synthesize speech | Account credential, input text, voice ID, model ID, optional language and speaking settings, and output format | MP3 audio or a sanitized error |

The plugin sends the text supplied to the TTS step. Include only the text that should be spoken. It does not separately forward Dify conversation logs, user IDs or workspace IDs. It does not accept voice recordings, create voice clones, call analytics services or let users supply a destination URL. Breeze may process technical and usage metadata for billing, service delivery, security and abuse prevention.

## Storage and retention

- **Plugin.** The plugin processes requests and audio in memory for the duration of each call. It does not persist audio, text, voice lists or API keys. Its logs and errors exclude credentials, input text, audio and raw provider responses.
- **Dify.** Your workspace manages credentials and may retain application inputs, outputs, files and execution logs. The workspace operator sets the applicable retention and access policies. Ask that operator to remove stored data or credentials. Dify Cloud users can also consult [Dify's privacy policy](https://dify.ai/privacy).
- **Breeze.** The plugin requests `enable_logging=false` to hide generations from the account's visible history. Breeze may still retain data. Under the [Breeze Privacy Policy](https://breezeblue.ai/legal/privacy), the general retention period for account data, user content, reference recordings, private voices, outputs and related metadata extends up to one year after the account's last activity. Enterprise agreements can set different periods. Legal obligations, fraud prevention, security, disputes and backups may require some data to be kept longer.

Breeze may use submitted content for model training and improvement under its privacy policy and applicable consent requirements. You can opt out through Breeze account settings or by emailing [contact@breezeblue.ai](mailto:contact@breezeblue.ai). Once processed, the opt-out applies to new submissions. To request access or deletion, contact Breeze at the same address and identify your account. Never send an API key in a support request.

## Voice authorization and abuse prevention

A saved voice may be a clone. Before using it, obtain and retain all required permissions from the speaker or rights holder for the intended use. Access to a voice ID alone does not establish consent. The plugin cannot independently verify the speaker's authorization.

Workspace administrators should restrict provider access to trusted users, review voices before enabling them in shared applications, and revoke compromised credentials promptly. Stop using a voice if permission expires or is withdrawn.

Unauthorized impersonation, fraud, phishing and deceptive uses are prohibited under the [Breeze Terms of Service](https://breezeblue.ai/legal/terms). Breeze applies [account and concurrency limits](https://docs.breezeblue.ai/reference/rate-limits) and may investigate abuse, restrict access or remove content. Report suspected abuse to [contact@breezeblue.ai](mailto:contact@breezeblue.ai) with the approximate time and request identifier if available.

When the administrator supplies an allowed list, the plugin only accepts those voice IDs. The workspace can see these IDs, including any private voice IDs intentionally shared by the administrator. With no configured list, the selector shows a sample of public voices and synthesis checks that the requested voice is public. The plugin does not maintain a shared voice cache.
