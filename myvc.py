#!/usr/bin/env python3
import os
import sys
import hashlib
import json
import shutil
from datetime import datetime
import argparse

MYVC_DIR = ".myvc"
OBJECTS_DIR = os.path.join(MYVC_DIR, "objects")
REFS_DIR = os.path.join(MYVC_DIR, "refs")
HEAD_FILE = os.path.join(MYVC_DIR, "HEAD")
INDEX_FILE = os.path.join(MYVC_DIR, "index")


def init():
    if os.path.exists(MYVC_DIR):
        print("Already a myvc repository")
        return

    os.makedirs(MYVC_DIR)
    os.makedirs(OBJECTS_DIR)
    os.makedirs(REFS_DIR)

    with open(HEAD_FILE, "w") as f:
        f.write("ref: refs/heads/master\n")

    with open(INDEX_FILE, "w") as f:
        json.dump({}, f)

    print(f"Initialized myvc repository in {os.path.abspath(MYVC_DIR)}")


def hash_object(data):
    sha = hashlib.sha256(data).hexdigest()
    obj_path = os.path.join(OBJECTS_DIR, sha)
    if not os.path.exists(obj_path):
        with open(obj_path, "wb") as f:
            f.write(data)
    return sha


def read_object(sha):
    obj_path = os.path.join(OBJECTS_DIR, sha)
    if not os.path.exists(obj_path):
        return None
    with open(obj_path, "rb") as f:
        return f.read()


def add(file_path):
    if not os.path.exists(MYVC_DIR):
        print("Not a myvc repository")
        return

    if not os.path.exists(file_path):
        print(f"File {file_path} does not exist")
        return

    if os.path.isdir(file_path):
        print("Cannot add directories, only files")
        return

    with open(file_path, "rb") as f:
        content = f.read()

    sha = hash_object(content)

    with open(INDEX_FILE, "r") as f:
        index = json.load(f)

    index[file_path] = sha

    with open(INDEX_FILE, "w") as f:
        json.dump(index, f, indent=2)

    print(f"Added {file_path}")


def get_head_commit():
    if not os.path.exists(HEAD_FILE):
        return None
    with open(HEAD_FILE, "r") as f:
        ref = f.read().strip()
    if ref.startswith("ref: "):
        ref_path = os.path.join(MYVC_DIR, ref[5:])
        if os.path.exists(ref_path):
            with open(ref_path, "r") as f:
                return f.read().strip()
        return None
    return ref


def update_ref(commit_sha):
    with open(HEAD_FILE, "r") as f:
        ref = f.read().strip()
    if ref.startswith("ref: "):
        ref_path = os.path.join(MYVC_DIR, ref[5:])
        os.makedirs(os.path.dirname(ref_path), exist_ok=True)
        with open(ref_path, "w") as f:
            f.write(commit_sha)


def commit(message):
    if not os.path.exists(MYVC_DIR):
        print("Not a myvc repository")
        return

    with open(INDEX_FILE, "r") as f:
        index = json.load(f)

    if not index:
        print("Nothing to commit")
        return

    tree_sha = hash_object(json.dumps(index).encode())

    parent = get_head_commit()

    commit_data = {
        "tree": tree_sha,
        "parent": parent,
        "timestamp": datetime.now().isoformat(),
        "message": message
    }

    commit_sha = hash_object(json.dumps(commit_data).encode())

    update_ref(commit_sha)

    with open(INDEX_FILE, "w") as f:
        json.dump({}, f)

    print(f"Committed {commit_sha[:8]}: {message}")


def log():
    if not os.path.exists(MYVC_DIR):
        print("Not a myvc repository")
        return

    commit_sha = get_head_commit()
    if not commit_sha:
        print("No commits yet")
        return

    while commit_sha:
        commit_data = json.loads(read_object(commit_sha))
        dt = datetime.fromisoformat(commit_data["timestamp"])
        print(f"commit {commit_sha[:8]}")
        print(f"Date:   {dt.strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"        {commit_data['message']}")
        print()
        commit_sha = commit_data["parent"]


def get_commit_tree(commit_sha):
    commit_data = json.loads(read_object(commit_sha))
    tree_data = json.loads(read_object(commit_data["tree"]))
    return tree_data


def checkout(commit_hash):
    if not os.path.exists(MYVC_DIR):
        print("Not a myvc repository")
        return

    full_hash = None
    for obj in os.listdir(OBJECTS_DIR):
        if obj.startswith(commit_hash):
            full_hash = obj
            break

    if not full_hash:
        print(f"Commit {commit_hash} not found")
        return

    tree = get_commit_tree(full_hash)
    target_files = set(tree.keys())

    current_files = set()
    for root, dirs, files in os.walk("."):
        if MYVC_DIR in root:
            continue
        for f in files:
            path = os.path.join(root, f)
            if path.startswith("./"):
                path = path[2:]
            current_files.add(path)

    for f in current_files:
        if f != "myvc.py" and f not in target_files:
            os.remove(f)

    for file_path in target_files:
        obj_data = read_object(tree[file_path])
        os.makedirs(os.path.dirname(file_path) or ".", exist_ok=True)
        with open(file_path, "wb") as f:
            f.write(obj_data)

    update_ref(full_hash)

    with open(INDEX_FILE, "w") as f:
        json.dump({}, f)

    print(f"Checked out {full_hash[:8]}")


def diff(commit1=None, commit2=None):
    if not os.path.exists(MYVC_DIR):
        print("Not a myvc repository")
        return

    if not commit1:
        print("Need at least one commit")
        return

    def find_commit(prefix):
        for obj in os.listdir(OBJECTS_DIR):
            if obj.startswith(prefix):
                return obj
        return None

    c1 = find_commit(commit1)
    if not c1:
        print(f"Commit {commit1} not found")
        return

    treeA = get_commit_tree(c1)

    if commit2:
        c2 = find_commit(commit2)
        if not c2:
            print(f"Commit {commit2} not found")
            return
        treeB = get_commit_tree(c2)
    else:
        treeB = {}
        for root, dirs, files in os.walk("."):
            if MYVC_DIR in root:
                continue
            for f in files:
                path = os.path.join(root, f)
                if path.startswith("./"):
                    path = path[2:]
                if path == "myvc.py":
                    continue
                with open(path, "rb") as fobj:
                    treeB[path] = hashlib.sha256(fobj.read()).hexdigest()

    filesA = set(treeA.keys())
    filesB = set(treeB.keys())

    DELETED = filesA - filesB
    ADDED = filesB - filesA
    MODIFIED = set()

    for f in filesA & filesB:
        if treeA[f] != treeB[f]:
            MODIFIED.add(f)

    if DELETED:
        print("DELETED:")
        for f in sorted(DELETED):
            print(f"  - {f}")

    if ADDED:
        print("ADDED:")
        for f in sorted(ADDED):
            print(f"  + {f}")

    if MODIFIED:
        print("MODIFIED:")
        for f in sorted(MODIFIED):
            print(f"  * {f}")

    if not DELETED and not ADDED and not MODIFIED:
        print("No changes")


def branch(name):
    if not os.path.exists(MYVC_DIR):
        print("Not a myvc repository")
        return

    head_commit = get_head_commit()
    if not head_commit:
        print("No commits yet")
        return

    ref_path = os.path.join(REFS_DIR, "heads", name)
    os.makedirs(os.path.dirname(ref_path), exist_ok=True)
    with open(ref_path, "w") as f:
        f.write(head_commit)

    print(f"Created branch {name}")


def status():
    if not os.path.exists(MYVC_DIR):
        print("Not a myvc repository")
        return

    head_commit = get_head_commit()
    if not head_commit:
        print("No commits yet")
    else:
        print(f"On commit {head_commit[:8]}")

    with open(INDEX_FILE, "r") as f:
        index = json.load(f)

    if index:
        print("\nStaged files:")
        for f in sorted(index.keys()):
            print(f"  {f}")

    if head_commit:
        tree = get_commit_tree(head_commit)
        current = {}
        for root, dirs, files in os.walk("."):
            if MYVC_DIR in root:
                continue
            for f in files:
                path = os.path.join(root, f)
                if path.startswith("./"):
                    path = path[2:]
                if path == "myvc.py":
                    continue
                with open(path, "rb") as fobj:
                    current[path] = hashlib.sha256(fobj.read()).hexdigest()

        files_tree = set(tree.keys())
        files_current = set(current.keys())

        modified = []
        deleted = []
        untracked = []

        for f in files_current & files_tree:
            if f not in index and current[f] != tree[f]:
                modified.append(f)

        for f in files_tree - files_current:
            if f not in index:
                deleted.append(f)

        for f in files_current - files_tree:
            if f not in index:
                untracked.append(f)

        if modified:
            print("\nModified files:")
            for f in sorted(modified):
                print(f"  * {f}")

        if deleted:
            print("\nDeleted files:")
            for f in sorted(deleted):
                print(f"  - {f}")

        if untracked:
            print("\nUntracked files:")
            for f in sorted(untracked):
                print(f"  ? {f}")


def main():
    parser = argparse.ArgumentParser(description="My Version Control")
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("init", help="Initialize repository")

    add_parser = subparsers.add_parser("add", help="Add file to staging")
    add_parser.add_argument("file", help="File to add")

    commit_parser = subparsers.add_parser("commit", help="Commit staged files")
    commit_parser.add_argument("-m", required=True, help="Commit message")

    subparsers.add_parser("log", help="Show commit history")

    checkout_parser = subparsers.add_parser("checkout", help="Checkout commit")
    checkout_parser.add_argument("commit_hash", help="Commit hash")

    diff_parser = subparsers.add_parser("diff", help="Show diff between commits")
    diff_parser.add_argument("commit1", nargs="?", help="First commit")
    diff_parser.add_argument("commit2", nargs="?", help="Second commit")

    branch_parser = subparsers.add_parser("branch", help="Create branch")
    branch_parser.add_argument("name", help="Branch name")

    subparsers.add_parser("status", help="Show working tree status")

    args = parser.parse_args()

    if args.command == "init":
        init()
    elif args.command == "add":
        add(args.file)
    elif args.command == "commit":
        commit(args.m)
    elif args.command == "log":
        log()
    elif args.command == "checkout":
        checkout(args.commit_hash)
    elif args.command == "diff":
        diff(args.commit1, args.commit2)
    elif args.command == "branch":
        branch(args.name)
    elif args.command == "status":
        status()


if __name__ == "__main__":
    main()
