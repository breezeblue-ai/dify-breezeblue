from dify_plugin import ModelProvider

from breeze import validate


class BreezeBlueProvider(ModelProvider):
    def validate_provider_credentials(self, credentials: dict) -> None:
        validate(credentials)
