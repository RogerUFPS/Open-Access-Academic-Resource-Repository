"""El perfil de despliegue y la API deben identificar el mismo modelo."""
import os
from pathlib import Path
import unittest
from unittest.mock import patch

from biblioteca_agent.config import Settings
from biblioteca_agent.model import ModelDefinition, ModelConfigurationError


class DeploymentConfigTests(unittest.TestCase):
    def test_profiles_keep_public_aliases_and_match_llama_server(self):
        root = Path(__file__).resolve().parents[1]
        self.assertEqual({p.stem for p in (root / 'deploy/models').glob('*.env')}, {'qwen', 'qwen3', 'qwen35'})
        for profile, name in (('qwen', 'qwen'), ('qwen3', 'qwen3'), ('qwen35', 'qwen35')):
            with self.subTest(profile=profile):
                values = dict(line.split('=', 1) for line in (root / f'deploy/models/{profile}.env').read_text().splitlines()
                              if line and not line.startswith('#'))
                with patch.dict(os.environ, values, clear=True):
                    settings = Settings.from_env()
                self.assertEqual(settings.model_name, name)
                self.assertIn(settings.served_model, settings.model_aliases)
                self.assertEqual(settings.served_model, values['LLAMA_ARG_ALIAS'])
                self.assertEqual(settings.model_checkpoint, values['LLAMA_ARG_HF_REPO'])
                self.assertEqual(values['MODEL_FILE'], values['LLAMA_ARG_HF_FILE'])
                self.assertTrue(values['MODEL_FILE'].endswith('.gguf'))
                self.assertEqual(settings.inference_request_options,
                                 {'chat_template_kwargs': {'enable_thinking': False}} if profile in {'qwen3', 'qwen35'} else {})

    def test_missing_endpoint_fails_instead_of_falling_back(self):
        definition = ModelDefinition('qwen', (), 'biblioteca-qwen3-8b', 'Qwen/Qwen3-8B-GGUF', '', '', {})
        with self.assertRaises(ModelConfigurationError):
            definition.endpoint()

    def test_invalid_inference_options_fail_at_startup(self):
        for raw in ('[]', '{broken'):
            with self.subTest(raw=raw), patch.dict(os.environ, {'AGENT_INFERENCE_OPTIONS_JSON': raw}, clear=True):
                with self.assertRaises(RuntimeError):
                    Settings.from_env()
