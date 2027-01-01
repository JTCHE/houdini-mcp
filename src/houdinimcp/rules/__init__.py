"""The rules that a call cannot break.

A rule sits on the `hou` calls that do the work, not on the tools: a script in
`execute` meets the same rule as a named tool. guard.py holds the calls. Each
other module holds one rule, and says why it refuses and what to do instead.

Two rules guard the files of every user: licence.py and cache_version.py. The
others are the taste of a user, off until the file of house.py names them.
"""
