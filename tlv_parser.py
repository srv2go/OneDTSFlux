class TLVParser:
    def __init__(self):
        self.emv_tags = {
            '4F': 'Application Identifier (AID)',
            '50': 'Application Label',
            '57': 'Track 2 Equivalent Data',
            '5A': 'Application Primary Account Number (PAN)',
            '5F20': 'Cardholder Name',
            '5F24': 'Application Expiration Date',
            '5F25': 'Application Effective Date',
            '5F28': 'Issuer Country Code',
            '5F2D': 'Language Preference',
            '5F30': 'Service Code',
            '5F34': 'Application PAN Sequence Number',
            '61': 'Application Template',
            '6F': 'File Control Information (FCI) Template',
            '70': 'EMV Data Template',
            '71': 'Issuer Script Template 1',
            '72': 'Issuer Script Template 2',
            '77': 'Response Message Template Format 2',
            '80': 'Response Message Template Format 1',
            '82': 'Application Interchange Profile',
            '84': 'Dedicated File (DF) Name',
            '87': 'Application Priority Indicator',
            '88': 'Short File Identifier (SFI)',
            '8C': 'Card Risk Management Data Object List 1 (CDOL1)',
            '8D': 'Card Risk Management Data Object List 2 (CDOL2)',
            '8E': 'Cardholder Verification Method (CVM) List',
            '8F': 'Certification Authority Public Key Index',
            '90': 'Issuer Public Key Certificate',
            '91': 'Issuer Authentication Data',
            '92': 'Issuer Public Key Remainder',
            '93': 'Signed Static Application Data',
            '94': 'Application File Locator (AFL)',
            '95': 'Terminal Verification Results',
            '9A': 'Transaction Date',
            '9C': 'Transaction Type',
            '9D': 'Directory Definition File (DDF) Name',
            '9F01': 'Acquirer Identifier',
            '9F02': 'Amount, Authorised (Numeric)',
            '9F03': 'Amount, Other (Numeric)',
            '9F04': 'Amount, Other (Binary)',
            '9F05': 'Application Usage Control',
            '9F06': 'Application Version Number (Reader)',
            '9F07': 'Application Usage Control',
            '9F08': 'Application Version Number (Card)',
            '9F09': 'Application Version Number (Terminal)',
            '9F0D': 'Issuer Action Code - Default',
            '9F0E': 'Issuer Action Code - Denial',
            '9F0F': 'Issuer Action Code - Online',
            '9F10': 'Issuer Application Data',
            '9F11': 'Issuer Code Table Index',
            '9F12': 'Application Preferred Name',
            '9F13': 'Last Online ATC Register',
            '9F15': 'Merchant Category Code',
            '9F16': 'Merchant Identifier',
            '9F1A': 'Terminal Country Code',
            '9F1B': 'Terminal Floor Limit',
            '9F1C': 'Terminal Identification',
            '9F1D': 'Terminal Risk Management Data',
            '9F1E': 'Interface Device (IFD) Serial Number',
            '9F1F': 'Track 1 Discretionary Data',
            '9F20': 'Track 2 Discretionary Data',
            '9F21': 'Transaction Time',
            '9F23': 'Upper Consecutive Offline Limit',
            '9F26': 'Application Cryptogram',
            '9F27': 'Cryptogram Information Data',
            '9F2A': 'Kernel Identifier',
            '9F2D': 'Extended Selection',
            '9F32': 'Issuer Public Key Exponent',
            '9F33': 'Terminal Capabilities',
            '9F34': 'Cardholder Verification Method (CVM) Results',
            '9F35': 'Terminal Type',
            '9F36': 'Application Transaction Counter (ATC)',
            '9F37': 'Unpredictable Number',
            '9F38': 'Processing Options Data Object List (PDOL)',
            '9F39': 'Point-of-Service (POS) Entry Mode',
            '9F3A': 'Amount, Reference Currency',
            '9F3B': 'Application Reference Currency',
            '9F3C': 'Transaction Reference Currency Code',
            '9F3D': 'Transaction Reference Currency Exponent',
            '9F40': 'Additional Terminal Capabilities',
            '9F41': 'Transaction Sequence Counter',
            '9F42': 'Application Currency Code',
            '9F43': 'Application Reference Currency Exponent',
            '9F44': 'Application Currency Exponent',
            '9F45': 'Data Authentication Code',
            '9F46': 'ICC Public Key Certificate',
            '9F47': 'ICC Public Key Exponent',
            '9F48': 'ICC Public Key Remainder',
            '9F49': 'Dynamic Data Authentication Data Object List (DDOL)',
            '9F4A': 'Static Data Authentication Tag List',
            '9F4B': 'Signed Dynamic Application Data',
            '9F4C': 'ICC Dynamic Number',
            '9F4D': 'Log Entry',
            '9F4E': 'Merchant Name and Location',
            '9F4F': 'Log Format',
            '9F66': 'Terminal Transaction Qualifiers (TTQ)',
            '9F6E': 'Form Factor Indicator',
            'A5': 'File Control Information (FCI) Proprietary Template',
            'BF0C': 'File Control Information (FCI) Issuer Discretionary Data',
            # Add more as needed from EMV specs
        }

    def parse_response(self, response):
        if not response or 'data' not in response:
            return {'parsed': {}, 'raw': response, 'formatted': 'No data to parse'}

        data = response['data']
        if isinstance(data, str):
            data = data.replace(' ', '').upper()

        parsed_data = self._parse_tlv(data)
        formatted = self.format_parsed(parsed_data, raw_data=data)

        return {
            'parsed': parsed_data,
            'raw': response,
            'formatted': formatted,
            'status_word': {
                'code': response.get('sw', ''),
                'description': response.get('sw_desc', '')
            }
        }

    def _parse_tlv(self, data, level=0):
        if not data:
            return {}

        result = {}
        index = 0

        while index < len(data):
            tag = self._parse_tag(data, index)
            index += len(tag)

            length, length_bytes = self._parse_length(data, index)
            index += length_bytes

            value = data[index:index + length * 2]
            index += length * 2

            tag_name = self.emv_tags.get(tag, f'Unknown Tag ({tag})')
            parsed_value = self._parse_value(tag, value)

            # Recursive parse if value is TLV
            nested = {}
            if self._is_tlv(value):
                nested = self._parse_tlv(value, level + 1)

            result[tag] = {
                'name': tag_name,
                'length': length,
                'value': value,
                'parsed_value': parsed_value,
                'nested': nested
            }

        return result

    def _is_tlv(self, data):
        if len(data) < 4:
            return False
        try:
            tag_byte = int(data[0:2], 16)
            if (tag_byte & 0x1F) == 0x1F or tag_byte in [int(t, 16) for t in self.emv_tags.keys()]:
                return True
        except ValueError:
            pass
        return False

    def _parse_tag(self, data, index):
        if index >= len(data):
            return ''

        first_byte = data[index:index+2]
        first_byte_int = int(first_byte, 16)

        if (first_byte_int & 0x1F) == 0x1F:
            tag = first_byte
            index += 2
            while index < len(data):
                next_byte = data[index:index+2]
                tag += next_byte
                next_byte_int = int(next_byte, 16)
                if not (next_byte_int & 0x80):
                    break
                index += 2
            return tag
        else:
            return first_byte

    def _parse_length(self, data, index):
        if index >= len(data):
            return 0, 0

        first_byte = data[index:index+2]
        first_byte_int = int(first_byte, 16)

        if first_byte_int & 0x80:
            num_bytes = first_byte_int & 0x7F
            length_bytes = 2 + num_bytes * 2
            length_data = data[index+2:index+2+num_bytes*2]
            length = int(length_data, 16) if length_data else 0
            return length, length_bytes
        else:
            return first_byte_int, 2

    def _parse_value(self, tag, value):
        try:
            if tag in ['50', '5F20', '5F2D', '9F12', '9F4E']:  # ASCII
                return bytes.fromhex(value).decode('ascii', errors='ignore').strip()

            elif tag in ['5F24', '5F25']:  # Date YYMMDD
                if len(value) == 6:
                    return f'20{value[0:2]}-{value[2:4]}-{value[4:6]}'
                return value

            elif tag in ['5F28', '9F1A', '9F3C', '9F42']:  # BCD numeric (country/currency code)
                return int(value, 16)

            elif tag == '87':  # Application Priority Indicator bits
                if len(value) == 2:
                    byte = int(value, 16)
                    bit8 = (byte >> 7) & 1
                    bits5_7 = (byte >> 4) & 7
                    bits1_4 = byte & 15
                    interp = f'byte 1 bit 8 = {bit8} {"Application may be selected without confirmation by the cardholder" if bit8 == 0 else "Must confirm"}\n'
                    interp += f'           bit 7-5 = {bits5_7:03b} RFU\n'
                    interp += f'           bit 4-1 = {bits1_4:04b} Order in which the application is to be listed or selected, ranging from 1–15, with 1 being highest priority'
                    return interp
                return value

            elif tag in ['82', '9F07', '9F33', '9F40']:  # Bit fields (AIP, Terminal Capabilities)
                return f'Binary: {bin(int(value, 16))[2:].zfill(len(value)*4)}'  # Add more specific bits if needed

            else:
                return value  # Hex default

        except Exception:
            return value

    def format_parsed(self, parsed, indent=0, raw_data=None):
        output = ''
        if raw_data:
            output += f'RAPDU : {raw_data}\n'
            output += f'Length : {len(raw_data) // 2}\n'  # Byte length

        for tag, info in parsed.items():
            output += ' ' * indent + f'Tag: {tag} {info["name"]}\n'
            output += ' ' * indent + f'Length : {info["length"]}\n'
            output += ' ' * indent + f'Value: {info["value"]}\n'
            if info['parsed_value'] and info['parsed_value'] != info['value']:
                output += ' ' * indent + f'{info["parsed_value"]}\n'
            if info['nested']:
                output += self.format_parsed(info['nested'], indent + 3)

        return output