# Hidden Files Fix for macOS SMB Shares

A Python script to find and fix hidden office documents on SMB shares from macOS. This addresses the issue where opened Word files get quarantine extended attributes that make them invisible in Finder.

## Features

- Single-pass efficient scanning optimized for SMB performance
- Finds hidden office files (Word, Excel, PowerPoint, etc.)
- Removes quarantine extended attributes
- Clears hidden flags
- Warns about SMB mount quarantine settings

## Usage

```bash
python3 hiddenfix.py /Volumes/YourNAS/path

## Requirements
macOS
- Python 3.6+
- Access to SMB share

## What it fixes
When SMB mounts have the quarantine flag enabled, opened Word files get the com.apple.quarantine extended attribute which makes them invisible in Finder. This script removes these attributes and unhides the files.
