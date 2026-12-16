#!/usr/bin/env python3
"""
Installer for macOS Finder Quick Action: Enhance OFX
Creates and installs 'Enhance OFX.workflow' into ~/Library/Services/
"""

import os
import plistlib
import shutil
import subprocess
import sys
import uuid

WORKFLOW_NAME = "Enhance OFX.workflow"
SERVICES_DIR = os.path.expanduser("~/Library/Services")


def generate_workflow_bundle(target_dir: str, python_script_path: str) -> str:
    """Generate the Automator Quick Action workflow bundle at target_dir."""
    workflow_path = os.path.join(target_dir, WORKFLOW_NAME)
    contents_dir = os.path.join(workflow_path, "Contents")
    resources_dir = os.path.join(contents_dir, "Resources")
    os.makedirs(resources_dir, exist_ok=True)

    # Copy enhance_ofx.py into Contents/Resources so the bundle is completely portable
    bundled_script = os.path.join(resources_dir, "enhance_ofx.py")
    if os.path.exists(python_script_path):
        shutil.copy2(python_script_path, bundled_script)
        os.chmod(bundled_script, 0o755)

    # Info.plist
    info_plist_data = {
        "CFBundleDevelopmentRegion": "English",
        "CFBundleGetInfoString": "Enhance OFX Quick Action",
        "CFBundleIdentifier": "com.user.services.enhance-ofx",
        "CFBundleInfoDictionaryVersion": "6.0",
        "CFBundleName": "Enhance OFX",
        "CFBundlePackageType": "BNDL",
        "CFBundleShortVersionString": "1.0",
        "CFBundleSignature": "????",
        "CFBundleVersion": "1.0",
        "NSPrincipalClass": "AMWorkflow",
        "NSServices": [
            {
                "NSBackgroundColorName": "background",
                "NSIconName": "NSActionTemplate",
                "NSMenuItem": {"default": "Enhance OFX"},
                "NSMessage": "runWorkflowAsService",
                "NSRequiredContext": {"NSApplicationIdentifier": "com.apple.finder"},
                "NSSendFileTypes": ["public.item"],
            }
        ],
    }

    with open(os.path.join(contents_dir, "Info.plist"), "wb") as f:
        plistlib.dump(info_plist_data, f)

    # Shell command invoked by Automator
    # Checks for the development copy first, then falls back to the self-contained bundled script
    command_script = f"""#!/bin/bash
export PATH="/Library/Frameworks/Python.framework/Versions/Current/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
PYTHON=$(command -v python3 || echo "/usr/bin/python3")

DEV_SCRIPT="{python_script_path}"
BUNDLE_SCRIPT="$HOME/Library/Services/Enhance OFX.workflow/Contents/Resources/enhance_ofx.py"

if [ -f "$DEV_SCRIPT" ]; then
    SCRIPT="$DEV_SCRIPT"
elif [ -f "$BUNDLE_SCRIPT" ]; then
    SCRIPT="$BUNDLE_SCRIPT"
else
    SCRIPT="$BUNDLE_SCRIPT"
fi

"$PYTHON" "$SCRIPT" --notify "$@"
"""

    action_uuid = str(uuid.uuid4()).upper()
    input_uuid = str(uuid.uuid4()).upper()
    output_uuid = str(uuid.uuid4()).upper()

    document_wflow_data = {
        "AMApplicationBuild": "528",
        "AMApplicationVersion": "2.10",
        "AMDocumentVersion": "2",
        "actions": [
            {
                "action": {
                    "AMAccepts": {
                        "Container": "List",
                        "Optional": True,
                        "Types": ["com.apple.cocoa.string"],
                    },
                    "AMActionVersion": "2.0.3",
                    "AMApplication": ["Automator"],
                    "AMParameterProperties": {
                        "COMMAND_STRING": {},
                        "CheckedForUserDefaultShell": {},
                        "inputMethod": {},
                        "shell": {},
                        "source": {},
                    },
                    "AMProvides": {
                        "Container": "List",
                        "Types": ["com.apple.cocoa.string"],
                    },
                    "ActionBundlePath": "/System/Library/Automator/Run Shell Script.action",
                    "ActionName": "Run Shell Script",
                    "ActionParameters": {
                        "COMMAND_STRING": command_script,
                        "CheckedForUserDefaultShell": True,
                        "inputMethod": 1,  # 1 = Pass input as arguments ($@)
                        "shell": "/bin/bash",
                        "source": "",
                    },
                    "BundleIdentifier": "com.apple.RunShellScript",
                    "CFBundleVersion": "2.0.3",
                    "CanShowSelectedItemsWhenRun": False,
                    "CanShowWhenRun": True,
                    "Category": ["AMCategoryUtilities"],
                    "Class Name": "RunShellScriptAction",
                    "InputUUID": input_uuid,
                    "Keywords": ["Shell", "Script", "Command", "Run", "Unix"],
                    "OutputUUID": output_uuid,
                    "UUID": action_uuid,
                    "UnlocalizedApplications": ["Automator"],
                    "arguments": {
                        "0": {"default value": 0, "name": "inputMethod", "required": "0", "type": "0", "uuid": "0"},
                        "1": {"default value": False, "name": "CheckedForUserDefaultShell", "required": "0", "type": "0", "uuid": "1"},
                        "2": {"default value": "", "name": "source", "required": "0", "type": "0", "uuid": "2"},
                        "3": {"default value": "", "name": "COMMAND_STRING", "required": "0", "type": "0", "uuid": "3"},
                        "4": {"default value": "/bin/sh", "name": "shell", "required": "0", "type": "0", "uuid": "4"},
                    },
                    "conversionLabel": 0,
                    "isViewVisible": 1,
                    "location": "727.000000:671.000000",
                    "nibPath": "/System/Library/Automator/Run Shell Script.action/Contents/Resources/Base.lproj/main.nib",
                },
                "isViewVisible": 1,
            }
        ],
        "connectors": {},
        "workflowMetaData": {
            "applicationBundleID": "com.apple.finder",
            "applicationBundleIDsByPath": {"/System/Library/CoreServices/Finder.app": "com.apple.finder"},
            "applicationPath": "/System/Library/CoreServices/Finder.app",
            "applicationPaths": ["/System/Library/CoreServices/Finder.app"],
            "inputTypeIdentifier": "com.apple.Automator.fileSystemObject",
            "outputTypeIdentifier": "com.apple.Automator.nothing",
            "presentationMode": 15,
            "processesInput": 0,
            "serviceApplicationBundleID": "com.apple.finder",
            "serviceApplicationPath": "/System/Library/CoreServices/Finder.app",
            "serviceInputTypeIdentifier": "com.apple.Automator.fileSystemObject",
            "serviceOutputTypeIdentifier": "com.apple.Automator.nothing",
            "serviceProcessesInput": 0,
            "systemImageName": "NSActionTemplate",
            "useAutomaticInputType": 0,
            "workflowTypeIdentifier": "com.apple.Automator.servicesMenu",
        },
    }

    with open(os.path.join(contents_dir, "document.wflow"), "wb") as f:
        plistlib.dump(document_wflow_data, f)

    return workflow_path


def install_quick_action() -> bool:
    """Build and install the Quick Action workflow into ~/Library/Services."""
    script_dir = os.path.dirname(os.path.abspath(__file__))
    enhance_script = os.path.join(script_dir, "enhance_ofx.py")

    if not os.path.exists(enhance_script):
        print(f"Error: enhance_ofx.py not found at {enhance_script}", file=sys.stderr)
        return False

    os.chmod(enhance_script, 0o755)

    # 1. Build locally in current project
    local_workflow = generate_workflow_bundle(script_dir, enhance_script)
    print(f"Generated local workflow: {local_workflow}")

    # 2. Copy to ~/Library/Services/
    os.makedirs(SERVICES_DIR, exist_ok=True)
    destination = os.path.join(SERVICES_DIR, WORKFLOW_NAME)

    if os.path.exists(destination):
        shutil.rmtree(destination)

    shutil.copytree(local_workflow, destination)
    print(f"Installed Quick Action to: {destination}")

    # 3. Strip quarantine attribute so macOS doesn't block it
    subprocess.run(["xattr", "-cr", destination], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    # 4. Refresh macOS services database
    subprocess.run(["touch", SERVICES_DIR], check=False)
    try:
        subprocess.run(
            ["/System/Library/CoreServices/pbs", "-flush"],
            check=False,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except Exception:
        pass

    print("\nInstallation complete! In Finder, you can now:")
    print("1. Select both the .csv and .ofx files.")
    print("2. Right-click and choose 'Quick Actions' > 'Enhance OFX'.")
    return True


if __name__ == "__main__":
    success = install_quick_action()
    sys.exit(0 if success else 1)
