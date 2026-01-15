# OneDTS SpectraSim

## R&D Simulation Platform for Payment Specification Development

**Version:** 1.0.0  
**Platform:** Windows 10/11

---

## 📋 Overview

OneDTS SpectraSim is a comprehensive R&D simulation platform designed for payment specification development and reference product simulation. It serves as a first line of defense for validating payment SDK implementations against EMV specifications.

### Key Features

- 🔬 **Simulation Campaign** - Configure and execute specification simulation runs with multiple card profiles
- 🔍 **APDU Command Explorer** - Explore and simulate APDU command sequences interactively
- 📱 **SDK Sandbox** - Safe environment for SDK experimentation and development
- 📊 **Simulation Results** - Comprehensive analytics and result tracking across campaigns
- 💾 **Campaign History** - Persistent storage of simulation results for SDK version comparison

---

## 🚀 Quick Start

### Prerequisites

1. **PC/SC Smart Card Reader** - Any USB contactless reader (e.g., ACR122U, HID Omnikey)
2. **Windows 10 or 11** - 64-bit recommended
3. **NFC-enabled Phone** with PersoBridge or Payment SDK app installed

### Installation

1. Extract the `OneDTS_SpectraSim` folder to your desired location
2. No additional installation required!

### Running the Application

1. **Double-click** `Launch_SpectraSim.bat`
2. Your default browser will open automatically to `http://localhost:8888`
3. Keep the command window open while using the application
4. Press `Ctrl+C` in the command window to stop the server

> **Note:** If the browser doesn't open automatically, manually navigate to `http://localhost:8888`

---

## 📖 User Guide

### Dashboard

The main dashboard provides an overview of:
- Connected PC/SC readers
- Quick access to all platform features
- Recent simulation activity

### Simulation Campaign

1. **Upload Manifest** - Load a card manifest JSON file containing test case definitions
2. **Select Reader** - Choose the connected PC/SC reader
3. **Select Simulations** - Choose which specification simulations to run
   - Group by **Category** (AAC, ARQC, etc.) or **Card Image**
4. **Campaign Name** - Enter a descriptive name (e.g., "PaymentSDK_v2.1.0_Regression")
5. **Start Campaign** - Execute the simulation run

#### PersoBridge Workflow

For each card profile:
1. Place PersoBridge device on reader
2. Click "Start PersoBridge" to load the profile
3. Remove PersoBridge device when prompted
4. Place Payment SDK device on reader
5. Click "Ready" to start simulation
6. View real-time APDU command execution

### APDU Command Explorer

Send custom APDU commands and analyze responses:
- **Preset Commands** - Quick access to common EMV commands
- **Custom APDU** - Enter any hex command
- **Response Analysis** - Automatic TLV parsing and status word interpretation
- **Command History** - Track all executed commands

### SDK Sandbox

Test in-app transaction flows:
- Configure transaction parameters
- Simulate various transaction scenarios
- Analyze cryptogram validation

### Simulation Results

View and analyze simulation history:
- **Filter by Campaign** - Compare results across SDK versions
- **Status Filtering** - View passed, failed, or skipped simulations
- **Date Range** - Focus on specific time periods
- **Export Options** - JSON, CSV, or PDF reports

---

## 📁 Card Manifest Format

The card manifest JSON file defines test cases and APDU sequences:

```json
{
  "manifest_name": "Example Manifest",
  "card_profiles": [
    {
      "profile_id": "Card_image_001",
      "test_cases": [
        {
          "test_name": "AAC_Process_01",
          "description": "Validate AAC cryptogram generation",
          "apdu_sequence": [
            {
              "name": "SELECT PPSE",
              "apdu": "00A404000E325041592E5359532E444446303100"
            },
            {
              "name": "SELECT AID",
              "apdu": "00A4040007A000000152301000"
            },
            {
              "name": "GPO",
              "apdu": "80A80000268324..."
            }
          ]
        }
      ]
    }
  ]
}
```

---

## 🔧 Troubleshooting

### Reader Not Detected

1. Ensure the reader is properly connected via USB
2. Check Windows Device Manager for the reader
3. Install reader drivers if necessary
4. Restart the application

### PersoBridge Not Responding

1. Ensure the PersoBridge app is set as the default NFC handler
2. Place the device firmly on the reader
3. Check that NFC is enabled on the device
4. Try removing and re-placing the device

### Connection Errors

1. Ensure only one application is accessing the reader
2. Close other smart card applications
3. Restart the reader (unplug and replug)
4. Restart SpectraSim

### Browser Issues

1. Clear browser cache and cookies
2. Try a different browser (Chrome recommended)
3. Check that JavaScript is enabled
4. Disable browser extensions that might interfere

---

## 📊 Interpreting Results

### Status Codes

| Status | Description |
|--------|-------------|
| ✅ **Passed** | All APDU commands returned expected responses |
| ❌ **Failed** | One or more commands returned unexpected responses |
| ⏭️ **Skipped** | Simulation was skipped by user |

### Common APDU Status Words

| SW1 SW2 | Meaning |
|---------|---------|
| 9000 | Success |
| 6A82 | Application not found |
| 6A86 | Incorrect P1/P2 parameters |
| 6985 | Conditions not satisfied |
| 6700 | Wrong length |

---

## 🔒 Security Notes

- This application runs a local web server on port 8888
- No data is transmitted externally
- All simulation results are stored locally
- The application only communicates with connected card readers

---

## 📞 Support

For issues or feature requests, please contact your OneDTS representative.

---

## 📝 Version History

### v1.0.0 (December 2025)
- Initial release
- Simulation Campaign with PersoBridge workflow
- APDU Command Explorer
- SDK Sandbox
- Campaign result persistence
- Category and Card Image grouping

---

**© 2025 OneDTS. All rights reserved.**
