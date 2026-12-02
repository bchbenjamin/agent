# Skill backup and migration

The owner's installed Hermes skills are backed up separately in a private
GitHub repository, hermes-skills-backup. The public infrastructure repository
contains only this operational guide, not the full native profile.

On 2 December 2026, live Hermes discovery reported 66 enabled skills
(39 built-in, 26 local, one community hub). The four Gravitas SKILL.md files
matched upstream udaysharmadev/Gravitas commit
d282233136781ee1f200321d85892eadd5a4f8a3 byte-for-byte. This verifies portable
skills, not the Antigravity/OpenCode enforcement plugins.

The initial private snapshot contains 448 non-hidden source/reference/script
files, 3,891,266 bytes. It includes MANIFEST.json with per-file SHA-256,
upstream Hermes revision caafe5389ae585ef77387a962aee05b1bcf17029,
an enabled-skill inventory and non-destructive restore.py. Hidden metadata,
caches, credentials, runtime configuration, conversation data and SOUL.md
are not part of the snapshot. The allowlist and credential-pattern scan are
heuristic, not a guarantee that arbitrary future skill files are safe.
No credential-pattern or other allowlist exclusions occurred among eligible
files in the first snapshot.

The private initial commit was cloned from GitHub and all 448 files were
restored and independently hash-verified into a temporary profile. No
existing profile files were overwritten. The temporary fixture was removed.

When migrating, install a compatible Hermes runtime, authenticate to GitHub
through an authorized method, clone the private backup, verify the manifest,
and restore into the desired profile's skills directory. Review third-party
scripts and platform-specific requirements before execution. Restore does
not configure plugins, permissions, model providers, credentials, or enabled
settings; compare the new profile's enabled inventory with ENABLED_SKILLS.txt.

SOUL.md now instructs Hermes to refresh this private snapshot after
owner-requested skill installations, removals or updates, verify privacy,
refresh hashes/inventory and test restore. This is an agent workflow
requirement, not an automatic sync daemon or scheduled backup.
