
[app]

# Application details
title = Instant Football Model
package.name = instantfootballmodel
package.domain = com.rasaqfootball
version = 1.0.0

# Source files
source.dir = .
source.include_exts = py,json,md,csv

# Python and Android dependencies
requirements = python3,kivy==2.3.1

# Application display
orientation = portrait
fullscreen = 0

# Android configuration
android.api = 35
android.minapi = 24
android.archs = arm64-v8a, armeabi-v7a
android.accept_sdk_license = True

# Permissions
android.permissions =

# Buildozer configuration
[buildozer]
log_level = 2
warn_on_root = 1
