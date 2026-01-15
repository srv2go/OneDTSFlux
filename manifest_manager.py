import json
from datetime import datetime

class ManifestManager:
    def __init__(self):
        self.manifest = None

    def load_manifest(self, file_path):
        try:
            with open(file_path, 'r') as file:
                manifest_data = json.load(file)

            self._validate_manifest(manifest_data)
            self.manifest = manifest_data
            return self
        except Exception as e:
            raise Exception(f"Failed to load manifest: {str(e)}")

    def _validate_manifest(self, manifest_data):
        required_sections = ['generation_info', 'card_manifest']
        for section in required_sections:
            if section not in manifest_data:
                raise Exception(f"Missing required section: {section}")

        gen_info = manifest_data['generation_info']
        required_gen_fields = ['timestamp', 'total_card_images', 'total_test_cases', 'total_apdus']
        for field in required_gen_fields:
            if field not in gen_info:
                raise Exception(f"Missing required field in generation_info: {field}")

    def get_summary(self):
        if not self.manifest:
            return None
        gen_info = self.manifest['generation_info']
        card_manifest = self.manifest['card_manifest']
        return {
            'generation_info': gen_info,
            'card_images': list(card_manifest.keys()),
            'total_test_cases': gen_info['total_test_cases'],
            'total_apdus': gen_info['total_apdus']
        }

    def get_card_images(self):
        if not self.manifest:
            return []
        return list(self.manifest['card_manifest'].keys())

    def get_test_cases(self, card_image=None):
        if not self.manifest:
            return []
        if card_image:
            return self.manifest['card_manifest'].get(card_image, {}).get('test_cases', [])
        all_tests = []
        for card_img, card_data in self.manifest['card_manifest'].items():
            for test in card_data['test_cases']:
                test['card_image'] = card_img
                all_tests.append(test)
        return all_tests