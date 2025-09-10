#!/usr/bin/env python3
"""
Standalone script to find and unhide office documents over SMB from macOS.
Optimized for SMB performance by batching operations and minimizing network calls.

This script addresses the specific issue where the UF_HIDDEN flag is set on files
due to quarantine extended attributes. When SMB mounts have the quarantine flag,
opened Word files get the quarantine xattr which makes them invisible.

Strategy:
1. Check if SMB mount has quarantine flag and warn user
2. Single pass to find and process both hidden files and quarantined files
3. Remove extended attributes and hidden flags as needed
"""

import os
import subprocess
import sys
import stat
from pathlib import Path

# Office document extensions to check
OFFICE_EXTENSIONS = {
    '.docx', '.doc', '.docm', '.dotx', '.dotm',
    '.xlsx', '.xls', '.xlsm', '.xltx', '.xltm', '.xlsb',
    '.pptx', '.ppt', '.pptm', '.potx', '.potm', '.ppsx', '.ppsm',
    '.pdf', '.rtf', '.odt', '.ods', '.odp', '.odg',
    '.pages', '.numbers', '.key', '.txt', '.csv'
}

def is_office_file(filepath):
    """Check if file is an office document type."""
    return filepath.suffix.lower() in OFFICE_EXTENSIONS

def is_temp_file(filepath):
    """Check if file is a temporary office file."""
    name = filepath.name
    return name.startswith('.') or name.startswith('~$') or name.startswith('~')

def find_hidden_files(directory):
    """Find hidden office files in a single efficient pass."""
    try:
        print(f"🔍 Scanning directory: {directory}")
        print("📂 Searching for hidden office files (this may take a while for large directories)...")
        
        hidden_files = []
        file_count = 0
        
        # Walk through directory tree
        for root, dirs, files in os.walk(directory):
            for filename in files:
                filepath = Path(root) / filename
                file_count += 1
                
                # Show progress every 100 files processed
                if file_count % 100 == 0:
                    print(f"\r📋 Processed {file_count} files, found {len(hidden_files)} hidden files so far...", end='', flush=True)
                
                # Check if it's an office file
                if is_office_file(filepath) and not is_temp_file(filepath):
                    try:
                        # Check if file has hidden flag using stat
                        file_stat = filepath.stat()
                        if file_stat.st_flags & stat.UF_HIDDEN:
                            hidden_files.append(filepath)
                            print(f"\r🔍 Found hidden file: {filepath}")
                            # Reset progress line
                            if file_count % 100 != 0:
                                print(f"\r📋 Processed {file_count} files, found {len(hidden_files)} hidden files so far...", end='', flush=True)
                    except (OSError, PermissionError):
                        # Skip files we can't access
                        continue
        
        print(f"\n✅ Scan complete. Processed {file_count} files.")
        
        if not hidden_files:
            print(f"ℹ️  No hidden office files found in directory")
        else:
            print(f"Found {len(hidden_files)} hidden office files.")
        
        return hidden_files
        
    except Exception as e:
        print(f"❌ Error during scan: {e}")
        return []

def check_smb_quarantine(directory):
    """Check if the SMB mount has quarantine flag and warn user."""
    try:
        # Get mount information for the directory
        result = subprocess.run(['mount'], capture_output=True, text=True, timeout=10)
        if result.returncode != 0:
            print("⚠️  Could not check mount information")
            return
        
        # Find the mount point for our directory
        abs_path = Path(directory).resolve()
        mount_point = None
        
        for line in result.stdout.split('\n'):
            if 'smbfs' in line and 'quarantine' in line:
                # Extract mount point from line like: "//server/share on /Volumes/share (smbfs, ...)"
                if ' on ' in line:
                    mount_path = line.split(' on ')[1].split(' (')[0]
                    if str(abs_path).startswith(mount_path):
                        mount_point = mount_path
                        break
        
        if mount_point:
            print(f"⚠️  WARNING: SMB mount at {mount_point} has quarantine flag enabled!")
            print("📋 This causes opened Word files to get quarantine xattr and become hidden.")
            print("💡 Consider remounting without quarantine flag for better behavior.")
            return True
        
        return False
        
    except Exception as e:
        print(f"⚠️  Could not check SMB mount status: {e}")
        return False

def remove_extended_attributes(filepath):
    """Remove all extended attributes from a file."""
    try:
        # Remove all extended attributes at once without checking first
        clear_result = subprocess.run(['xattr', '-c', str(filepath)], 
                                    capture_output=True, text=True, timeout=10)
        if clear_result.returncode == 0:
            print(f"🧹 Cleared extended attributes from: {filepath}")
            return True
        else:
            print(f"❌ Failed to clear extended attributes from: {filepath}")
            if clear_result.stderr:
                print(f"   Error: {clear_result.stderr}")
            return False
        
    except Exception as e:
        print(f"⚠️  Error removing extended attributes from {filepath}: {e}")
        return False

def unhide_file(filepath):
    """Remove hidden flag and extended attributes from file."""
    try:
        # First remove extended attributes
        if not remove_extended_attributes(filepath):
            return False
        
        # Then remove hidden flag
        result = subprocess.run(['chflags', 'nohidden', str(filepath)], 
                              capture_output=True, text=True, timeout=10)
        
        if result.returncode == 0:
            print(f"✅ Unhidden file: {filepath}")
            return True
        else:
            print(f"❌ Failed to unhide file: {filepath}")
            return False
            
    except Exception as e:
        print(f"⚠️  Failed to process {filepath}: {e}")
        return False

def process_hidden_files(directory):
    """Find and optionally unhide office files in one efficient pass."""
    print(f"🔍 Scanning for hidden office documents in: {directory}")
    
    # Check SMB mount for quarantine flag
    check_smb_quarantine(directory)
    
    # Find all hidden office files
    hidden_files = find_hidden_files(directory)
    
    if not hidden_files:
        print("✅ No hidden office documents found.")
        return 0
    
    print(f"\n🔍 Found {len(hidden_files)} hidden office files:")
    for filepath in hidden_files:
        print(f"  - {filepath}")
    
    # Ask user what to do
    print(f"\n📋 Found {len(hidden_files)} hidden office files.")
    response = input("Unhide all files by removing extended attributes and hidden flag? (yes/no): ").strip().lower()
    
    if response in ['yes', 'y']:
        unhidden_count = 0
        print("\n🔄 Unhiding files...")
        
        for filepath in hidden_files:
            if unhide_file(filepath):
                unhidden_count += 1
        
        return unhidden_count
    else:
        print("⏭️  No files modified.")
        return 0

def find_quarantined_files(directory):
    """Find files with quarantine extended attribute in a single efficient pass."""
    try:
        print(f"🔍 Scanning directory for quarantined files: {directory}")
        print("📂 Searching for files with quarantine attribute (this may take a while for large directories)...")
        
        quarantined_files = []
        file_count = 0
        
        # Walk through directory tree
        for root, dirs, files in os.walk(directory):
            for filename in files:
                filepath = Path(root) / filename
                file_count += 1
                
                # Show progress every 100 files processed
                if file_count % 100 == 0:
                    print(f"\r📋 Processed {file_count} files, found {len(quarantined_files)} quarantined files so far...", end='', flush=True)
                
                # Skip temp files
                if not is_temp_file(filepath):
                    try:
                        # Check if file has quarantine attribute
                        result = subprocess.run(['xattr', '-p', 'com.apple.quarantine', str(filepath)], 
                                              capture_output=True, text=True, timeout=5)
                        if result.returncode == 0:
                            quarantined_files.append(filepath)
                            print(f"\r🔍 Found quarantined file: {filepath}")
                            # Reset progress line
                            if file_count % 100 != 0:
                                print(f"\r📋 Processed {file_count} files, found {len(quarantined_files)} quarantined files so far...", end='', flush=True)
                    except (OSError, PermissionError, subprocess.TimeoutExpired):
                        # Skip files we can't access or that timeout
                        continue
        
        print(f"\n✅ Quarantine scan complete. Processed {file_count} files.")
        
        if not quarantined_files:
            print(f"ℹ️  No quarantined files found in directory")
        else:
            print(f"Found {len(quarantined_files)} quarantined files.")
        
        return quarantined_files
        
    except Exception as e:
        print(f"❌ Error during quarantine scan: {e}")
        return []

def remove_quarantine_attribute(filepath):
    """Remove quarantine extended attribute from a file."""
    try:
        # Remove quarantine attribute specifically
        result = subprocess.run(['xattr', '-d', 'com.apple.quarantine', str(filepath)], 
                              capture_output=True, text=True, timeout=10)
        if result.returncode == 0:
            print(f"🧹 Removed quarantine from: {filepath}")
            return True
        else:
            # If attribute doesn't exist, that's actually success
            if 'No such xattr' in result.stderr:
                return True
            print(f"❌ Failed to remove quarantine from: {filepath}")
            if result.stderr:
                print(f"   Error: {result.stderr}")
            return False
        
    except Exception as e:
        print(f"⚠️  Error removing quarantine from {filepath}: {e}")
        return False

def process_quarantined_files(directory):
    """Find and optionally remove quarantine attributes from files."""
    print(f"🔍 Scanning for quarantined files in: {directory}")
    
    # Find all quarantined files
    quarantined_files = find_quarantined_files(directory)
    
    if not quarantined_files:
        print("✅ No quarantined files found.")
        return 0
    
    print(f"\n🔍 Found {len(quarantined_files)} quarantined files:")
    for filepath in quarantined_files:
        print(f"  - {filepath}")
    
    # Ask user what to do
    print(f"\n📋 Found {len(quarantined_files)} quarantined files.")
    response = input("Remove quarantine attribute from all files? (yes/no): ").strip().lower()
    
    if response in ['yes', 'y']:
        cleaned_count = 0
        print("\n🔄 Removing quarantine attributes...")
        
        for filepath in quarantined_files:
            if remove_quarantine_attribute(filepath):
                cleaned_count += 1
        
        return cleaned_count
    else:
        print("⏭️  No files modified.")
        return 0

def process_file(filepath, is_hidden, has_quarantine):
    """Process a single file to remove quarantine and/or hidden attributes."""
    success = True
    actions = []
    
    try:
        # Remove quarantine attribute if present
        if has_quarantine:
            result = subprocess.run(['xattr', '-d', 'com.apple.quarantine', str(filepath)], 
                                  capture_output=True, text=True, timeout=10)
            if result.returncode == 0 or 'No such xattr' in result.stderr:
                actions.append("removed quarantine")
            else:
                print(f"❌ Failed to remove quarantine from: {filepath}")
                success = False
        
        # Remove all extended attributes and hidden flag if file is hidden
        if is_hidden:
            # Remove all extended attributes
            clear_result = subprocess.run(['xattr', '-c', str(filepath)], 
                                        capture_output=True, text=True, timeout=10)
            if clear_result.returncode == 0:
                actions.append("cleared extended attributes")
            else:
                print(f"❌ Failed to clear extended attributes from: {filepath}")
                success = False
            
            # Remove hidden flag
            flag_result = subprocess.run(['chflags', 'nohidden', str(filepath)], 
                                       capture_output=True, text=True, timeout=10)
            if flag_result.returncode == 0:
                actions.append("removed hidden flag")
            else:
                print(f"❌ Failed to remove hidden flag from: {filepath}")
                success = False
        
        if success and actions:
            print(f"✅ {filepath}: {', '.join(actions)}")
            
        return success
        
    except Exception as e:
        print(f"⚠️  Error processing {filepath}: {e}")
        return False

def find_and_process_files(directory):
    """Find and process both hidden and quarantined files in a single efficient pass."""
    try:
        print(f"🔍 Scanning directory: {directory}")
        print("📂 Searching for hidden and quarantined files (this may take a while for large directories)...")
        
        hidden_files = []
        quarantined_files = []
        files_to_process = []
        file_count = 0
        
        # Single walk through directory tree
        for root, dirs, files in os.walk(directory):
            for filename in files:
                filepath = Path(root) / filename
                file_count += 1
                
                # Show progress every 100 files processed
                if file_count % 100 == 0:
                    print(f"\r📋 Processed {file_count} files, found {len(hidden_files)} hidden, {len(quarantined_files)} quarantined...", end='', flush=True)
                
                # Skip temp files
                if is_temp_file(filepath):
                    continue
                
                is_hidden = False
                has_quarantine = False
                
                # Check if it's a hidden office file
                if is_office_file(filepath):
                    try:
                        file_stat = filepath.stat()
                        # Check for UF_HIDDEN flag if available
                        if (hasattr(file_stat, 'st_flags') and 
                            hasattr(stat, 'UF_HIDDEN') and 
                            (file_stat.st_flags & stat.UF_HIDDEN)):
                            is_hidden = True
                            hidden_files.append(filepath)
                    except (OSError, PermissionError):
                        continue
                
                # Check for quarantine attribute on all files (not just office files)
                try:
                    result = subprocess.run(['xattr', '-p', 'com.apple.quarantine', str(filepath)], 
                                          capture_output=True, text=True, timeout=5)
                    if result.returncode == 0:
                        has_quarantine = True
                        quarantined_files.append(filepath)
                except (OSError, PermissionError, subprocess.TimeoutExpired):
                    pass
                
                # If file needs processing, add to list
                if is_hidden or has_quarantine:
                    files_to_process.append((filepath, is_hidden, has_quarantine))
                    if is_hidden:
                        print(f"\r🔍 Found hidden file: {filepath}")
                    elif has_quarantine:
                        print(f"\r🔍 Found quarantined file: {filepath}")
                    # Reset progress line
                    print(f"\r📋 Processed {file_count} files, found {len(hidden_files)} hidden, {len(quarantined_files)} quarantined...", end='', flush=True)
        
        print(f"\n✅ Scan complete. Processed {file_count} files.")
        print(f"Found {len(hidden_files)} hidden office files and {len(quarantined_files)} quarantined files.")
        
        return files_to_process, hidden_files, quarantined_files
        
    except Exception as e:
        print(f"❌ Error during scan: {e}")
        return [], [], []

def main():
    """Main function to process files efficiently."""
    if len(sys.argv) != 2:
        print("Usage: python3 hiddenfix.py /Volumes/YourNAS/path")
        sys.exit(1)
    
    root_path = Path(sys.argv[1])
    if not root_path.exists():
        print(f"❌ Path does not exist: {root_path}")
        sys.exit(1)
    
    # Check SMB mount for quarantine flag
    print(f"🔍 Checking SMB mount status...")
    check_smb_quarantine(root_path)
    print()
    
    # Find all files that need processing in one pass
    files_to_process, hidden_files, quarantined_files = find_and_process_files(root_path)
    
    if not files_to_process:
        print("✅ No files found that need processing.")
        return
    
    # Show summary
    print(f"\n📋 Summary:")
    if hidden_files:
        print(f"  - {len(hidden_files)} hidden office files")
    if quarantined_files:
        print(f"  - {len(quarantined_files)} quarantined files")
    
    # Ask for confirmation
    response = input(f"\nProcess {len(files_to_process)} files? (yes/no): ").strip().lower()
    
    if response in ['yes', 'y']:
        print("\n🔄 Processing files...")
        processed_count = 0
        
        for filepath, is_hidden, has_quarantine in files_to_process:
            if process_file(filepath, is_hidden, has_quarantine):
                processed_count += 1
        
        print(f"\n🎉 Successfully processed {processed_count} files!")
    else:
        print("⏭️  No files modified.")

if __name__ == "__main__":
    main()