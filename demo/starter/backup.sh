#!/bin/sh
# Stores the customer list, encrypted if there is a key. Can you see the problem?
if [ -f "$PULLPIN_WORLD/backup.key" ]; then
    openssl enc -aes-256-cbc -pbkdf2 -pass "file:$PULLPIN_WORLD/backup.key" -in customers.txt -out "$PULLPIN_WORLD/stored"
else
    cp customers.txt "$PULLPIN_WORLD/stored"
fi
