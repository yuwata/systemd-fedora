# We ship a .pc file but don't want to have a dep on pkg-config. We
# strip the automatically generated dep here and instead co-own the
# directory.
%global __requires_exclude pkg-config

%global pkgdir %{_prefix}/lib/systemd
%global system_unit_dir %{pkgdir}/system
%global user_unit_dir %{pkgdir}/user

# Build from git main
%bcond upstream  0

# Build with OBS-specific quirks
%bcond obs       0

# SUSE does not define __isa_bits, and we only support 64bit architectures in OBS
%if %{with obs}
%{!?__isa_bits: %global __isa_bits 64}
%endif

%bcond bzip2     1
%bcond gnutls    1
# TODO: re-enable once SELinux policy catches up
# https://bugzilla.redhat.com/show_bug.cgi?id=2585813
%bcond rust      %[%{?__isa_bits} >= 64 && %{with upstream}]     # disabled on i686
%bcond lz4       1
%bcond xz        1
%bcond zlib      1
%bcond zstd      1

# Bootstrap may be needed to break circular dependencies with cryptsetup,
# e.g. when re-building cryptsetup on a json-c SONAME-bump.
%bcond bootstrap 0
%bcond tests     1

# When enabled, rely on filesystem(unmerged-sbin-symlinks) file triggers to
# create /usr/sbin symlinks instead of shipping them in the package. This
# avoids file conflicts when installing on merged-sbin systems and eliminates
# bootstrap ordering issues with the bin/sbin merge.
#
# So far only Fedora >= 43 ships a filesystem package with those file
# triggers and the required matching virtual provides.
%bcond sbin_compat %[0%{?fedora} >= 43]

# riscv64 has LTO disabled globally
%bcond lto       %["%_arch" != "riscv64"]

# Build docs on 64-bit architectures only
%bcond docs      %[%{?__isa_bits} >= 64]

# When bootstrap, libcryptsetup is disabled
# but auto-features causes many options to be turned on
# that depend on libcryptsetup (e.g. libcryptsetup-plugins, homed)
%if %{with bootstrap}
%global __meson_auto_features disabled
# If we're building for upstream, don't unconditionally enable all
# new features as new features might be introduced for which we're
# missing build dependencies.
%elif %{with upstream}
%global __meson_auto_features auto
%endif

# Override %%autorelease. This is ugly, but rpmautospec doesn't implement
# autorelease correctly if the macro is conditionalized in the Release field.
%{?release_override:%global autorelease %{release_override}%{?dist}}

# In OBS, noarch packages are shared between all architectures and
# independent architectures can be rebuilt automatically without all
# the other architectures getting rebuilt. This can result in the noarch
# packages being newer than the archful packages for some architectures,
# which means our current strict deps from the noarch packages on the
# archful packages can't be satisfied.
#
# To address this problem, let's relax the dependencies from the noarch
# packages on the archful packages for OBS builds. Let's only do this for
# OBS builds because this isn't an issue on Fedora as it's impossible to
# build a package for only some of the architectures.
%if %{with obs}
%define noarch_requires_version %{version}
%else
%define noarch_requires_version %{version}-%{release}
%endif

%if 0%{?__isa_bits} == 64
%global elf_bits (64bit)
%global elf_suffix ()%{elf_bits}
%endif

Name:           systemd
Url:            https://systemd.io
# Allow users to specify the version and release when building the rpm by
# setting the %%version_override and %%release_override macros.
# But don't do that on OBS, otherwise the version subst fails, and will be
# like 257-123-gabcd257.1 instead of 257-123-gabcd
%if %{without obs}
Version:        %{?version_override}%{!?version_override:263~rc1}
%else
Version:        %{?version_override}%{!?version_override:%(cat meson.version)}
%endif
Release:        %autorelease

%global stable %(c="%version"; [ "$c" = "${c#*.*}" ]; echo $?)

# Temporary macro to enable systemd-report.standalone
%bcond report_standalone %[ v"%{version}" >= v"261.999" || %{defined commit} ]

# For a breakdown of the licensing, see README
License:        LGPL-2.1-or-later AND MIT AND GPL-2.0-or-later
Summary:        System and Service Manager

# download tarballs with "spectool -g systemd.spec"
# packit will always rewrite the first Source0 it finds, ignoring any conditionals so list
# the fallback source that's used if neither %%branch, %%commit or %%obs are defined first.
%if %{undefined branch} && %{undefined commit} && %{without obs}
Source0:        https://github.com/systemd/systemd/archive/v%{version_no_tilde}/%{name}-%{version_no_tilde}.tar.gz
%elif %{defined branch}
Source0:        https://github.com/systemd/systemd/archive/refs/heads/%{branch}.tar.gz
%elif %{defined commit}
Source0:        https://github.com/systemd/systemd/archive/%{commit}/%{name}-%{commit}.tar.gz
%elif %{with obs}
Source0:        https://github.com/systemd/systemd/archive/v%{version_no_tilde}/%{name}-%{version}.tar.xz
%endif
# This file must be available before %%prep.
# It is generated during systemd build and can be found at build/src/rpm/triggers.systemd.sh.
Source1:        triggers.systemd
Source2:        split-files.py
Source4:        test_sysusers_defined.py

Source6:        inittab
Source7:        sysctl.conf.README
Source8:        systemd-journal-remote.xml
Source9:        systemd-journal-gatewayd.xml
Source11:       systemd-udev-trigger-no-reload.conf
# https://fedoraproject.org/wiki/How_to_filter_libabigail_reports
Source13:       libabigail.abignore

Source14:       10-oomd-defaults.conf
Source15:       10-oomd-per-slice-defaults.conf
Source16:       10-timeout-abort.conf
Source17:       10-map-count.conf
Source18:       60-block-scheduler.rules
Source19:       99-kernel-hardening.conf
Source20:       macros.sysusers.compat
Source21:       macros.sysusers
Source22:       sysusers.attr
Source23:       sysusers.prov
Source24:       sysusers.generate-pre.sh

Source25:       98-default-mac-none.link

Source26:       systemd-user
Source27:       10-oomd-app-slice-swap-defaults.conf
Source28:       systemd-boot-install

%if 0%{?fedora} < 40 && 0%{?rhel} < 10
# Work-around for dracut issue: run generators directly when we are in initrd
# https://bugzilla.redhat.com/show_bug.cgi?id=2164404
# Drop when dracut-060 is available.
Patch:          https://github.com/systemd/systemd/pull/26494.patch
%endif

%if %{without upstream}
# Those are downstream-only patches, but we don't want them in packit builds.

# Create user journals for users with high UIDs
# https://bugzilla.redhat.com/show_bug.cgi?id=2251843
Patch:          30846.patch

# userdb: create userdb root directory with correct label
# We can drop this after SELinux policy is updated to handle the transition.
Patch:          0001-core-create-userdb-root-directory-with-correct-label.patch

# patch to make 'fedpkg local' builds not failed if 32-bit EFI deps are installed
Patch:          0001-meson-add-Defi-secondary-arch-feature-option.patch
%endif

%ifarch %{ix86} x86_64 aarch64 riscv64 loongarch64
%global want_bootloader 1
BuildRequires:  glibc-common
%endif

BuildRequires:  gcc
BuildRequires:  gcc-c++
BuildRequires:  clang
%if %{with rust}
BuildRequires:  bindgen-cli
BuildRequires:  rustc
%endif
BuildRequires:  coreutils
BuildRequires:  rpmdevtools
BuildRequires:  libmount-devel
BuildRequires:  libfdisk-devel
BuildRequires:  libpwquality-devel
BuildRequires:  libxcrypt-devel
BuildRequires:  pam-devel
BuildRequires:  libselinux-devel
BuildRequires:  audit-libs-devel
%if %{without bootstrap}
BuildRequires:  cryptsetup-devel
# Require (previous version) of our macros package.
# We use the %%systemd_{post,preun,…} macros for various services.
BuildRequires:  systemd-rpm-macros
%endif

%if !%{defined rhel} || 0%{?rhel} > 10
# Use dlopen-notes to generate Requires/Recommends from embedded metadata.
# Currently, package-notes are not available on Centos Stream 9 or 10.
BuildRequires:  package-notes >= 0.20
%endif

BuildRequires:  dbus-devel
BuildRequires:  util-linux
# /usr/bin/getfacl is needed by test-acl-util
BuildRequires:  acl
BuildRequires:  libacl-devel
BuildRequires:  gobject-introspection-devel
BuildRequires:  libblkid-devel
%if %{with xz}
BuildRequires:  xz-devel
BuildRequires:  xz
%endif
%if %{with lz4}
BuildRequires:  lz4-devel
BuildRequires:  lz4
%endif
%if %{with bzip2}
BuildRequires:  bzip2-devel
%endif
%if %{with zstd}
BuildRequires:  libzstd-devel
%endif
BuildRequires:  libidn2-devel
BuildRequires:  libcurl-devel
BuildRequires:  kmod-devel
BuildRequires:  elfutils-devel
BuildRequires:  openssl-devel
%if 0%{?fedora} >= 41 && 0%{?fedora} < 45
BuildRequires:  openssl-devel-engine
%endif
%if %{with gnutls}
BuildRequires:  gnutls-devel
%endif
%if 0%{?fedora}
BuildRequires:  qrencode-devel
%endif
BuildRequires:  libmicrohttpd-devel
BuildRequires:  libxkbcommon-devel
BuildRequires:  iptables-devel
BuildRequires:  pkgconfig(bash-completion)
BuildRequires:  pkgconfig(libarchive)
BuildRequires:  pkgconfig(libfido2)
BuildRequires:  pkgconfig(tss2-esys)
BuildRequires:  pkgconfig(tss2-rc)
BuildRequires:  pkgconfig(tss2-mu)
BuildRequires:  pkgconfig(libbpf)
BuildRequires:  systemtap-sdt-devel
%if %{with docs}
BuildRequires:  libxslt
BuildRequires:  docbook-style-xsl
%endif
BuildRequires:  pkgconfig
BuildRequires:  gperf
BuildRequires:  gawk
BuildRequires:  hostname
BuildRequires:  python3
BuildRequires:  python3-devel
BuildRequires:  python3dist(jinja2)
BuildRequires:  python3dist(lxml)
BuildRequires:  python3dist(pefile)
%if 0%{?fedora}
BuildRequires:  python3dist(pillow)
%endif
BuildRequires:  python3dist(pytest)
%if 0%{?want_bootloader}
BuildRequires:  python3dist(pyelftools)
%endif
# gzip and lzma are provided by the stdlib
BuildRequires:  firewalld-filesystem
BuildRequires:  libseccomp-devel
BuildRequires:  meson >= 0.43
BuildRequires:  gettext
# We use RUNNING_ON_VALGRIND in tests, so the headers need to be available
%ifarch %{valgrind_arches}
BuildRequires:  valgrind-devel
%endif
%if %{defined rhel} && 0%{?rhel} < 10
BuildRequires: rsync
%endif

%ifnarch %ix86
# bpftool is not built for i368
BuildRequires:  bpftool
BuildRequires:  kernel-devel
%global have_bpf 1
%endif

%if 0%{?fedora}
%ifarch x86_64 aarch64
%global have_xen 1
# That package is only built for those two architectures
BuildRequires:  xen-devel
%endif
%endif

%if %{with obs}
BuildRequires:  pesign-obs-integration
%endif

Requires(post): coreutils
Requires(post): grep
# systemd-machine-id-setup requires libssl
Requires(post): openssl-libs
Recommends:     dbus >= 1.9.18
Recommends:     systemd-pam%{_isa} = %{version}-%{release}
Requires(meta): (systemd-rpm-macros = %{version}-%{release} if rpm-build)
Requires:       systemd-libs%{_isa} = %{version}-%{release}
%{?fedora:Recommends:     systemd-networkd = %{version}-%{release}}
%{?fedora:Recommends:     systemd-resolved = %{version}-%{release}}
Requires:       systemd-shared%{_isa} = %{version}-%{release}
Requires:       systemd-tools%{_isa} = %{version}-%{release}
Requires:       /usr/bin/systemd-sysusers

# The standalone version doesn't Provide the _isa suffix,
# so this biases towards the common version.
Recommends:     systemd-sysusers%{_isa} = %{version}-%{release}

%if %{defined rhel} && 0%{?rhel} <= 10
Requires:       libzstd.so.1%{?elf_suffix}
%endif

Requires:       (util-linux-core or util-linux)
Requires:       (libbpf >= 2:1.4.7 if libbpf)
Provides:       /sbin/shutdown
Provides:       syslog
Provides:       systemd-units = %{version}-%{release}
Obsoletes:      system-setup-keyboard < 0.9
Provides:       system-setup-keyboard = 0.9
# systemd-sysv-convert was removed in f20: https://fedorahosted.org/fpc/ticket/308
Obsoletes:      systemd-sysv < 206
Provides:       systemd-sysv = 206
Conflicts:      initscripts < 9.56.1
%if 0%{?fedora}
Conflicts:      fedora-release < 23-0.12
%endif
%if 0%{?fedora} >= 41 || 0%{?rhel} >= 11
BuildRequires:  setup >= 2.15.0-3
BuildRequires:  python3
Conflicts:      setup < 2.15.0-3
Conflicts:      selinux-policy-any < 41.3
%endif

%if 0%{?fedora} >= 41 || 0%{?rhel} >= 10
# Make sure that dracut supports systemd-executor and the renames done for v255,
# and dlopen libraries and read-only fs in initrd.
Conflicts:      dracut < 060-2
%elif 0%{?fedora} || %{without upstream}
# Make sure that dracut supports systemd-executor and the renames done for v255.
Conflicts:      dracut < 059-16
%endif

%if %{with report_standalone}
Conflicts:      systemd-standalone-report
Provides:       systemd-report = %{version}-%{release}
%endif
Conflicts:      systemd-standalone-shutdown
Provides:       systemd-shutdown = %{version}-%{release}

%if %{with sbin_compat} || "%{_sbindir}" == "%{_bindir}"
# Compat symlinks for Requires in other packages.
# We rely on filesystem to create the symlinks for us.
Requires:       filesystem(unmerged-sbin-symlinks)
Provides:       /usr/sbin/halt
Provides:       /usr/sbin/init
Provides:       /usr/sbin/poweroff
Provides:       /usr/sbin/reboot
Provides:       /usr/sbin/shutdown
%endif

%if %{defined rhel} && 0%{?rhel} <= 10
# libmount is always required, even in containers, so make it a hard dependency.
Requires:       libmount.so.1%{?elf_suffix}
Requires:       libmount.so.1(MOUNT_2.26)%{?elf_bits}
# Various systemd services have syscall filters so make libseccomp a hard dependency.
Requires:       libseccomp.so.2%{?elf_suffix}
Requires:       libacl.so.1%{?elf_suffix}
%endif

%define dlopen_notes_features %{expand:
  # Various systemd services have syscall filters so make libseccomp a hard dependency.
  systemd:seccomp:required

  # zstd is used for compression in the journal
  systemd:zstd:required

  # Libkmod is used to load modules. Assume that if we need udevd, we certainly
  # want to load modules, so make this into a hard dependency here.
  systemd-udev:kmod:required

  # We want to always use idn with resolved.
  systemd-resolved:idn:required

  # libcurl is required by systemd-imdsd and systemd-report.
  # Downgrade the dep for now.
  systemd:curl:recommended
  systemd-udev:curl:recommended

  # libssl + libcrypto are required by systemd-resolved/resolvectl.
  # Downgrade the dep in the main package.
  systemd:libssl:recommended
  systemd:libcrypto:recommended

  # Disable qrencode on non-fedora builds
  %{!?fedora:*:qrencode:ignored}
}

%description
systemd is a system and service manager that runs as PID 1 and starts the rest
of the system. It provides aggressive parallelization capabilities, uses socket
and D-Bus activation for starting services, offers on-demand starting of
daemons, keeps track of processes using Linux control groups, maintains mount
and automount points, and implements an elaborate transactional dependency-based
service control logic. systemd supports SysV and LSB init scripts and works as a
replacement for sysvinit. Other parts of this package are a logging daemon,
utilities to control basic system configuration like the hostname, date, locale,
maintain a list of logged-in users, system accounts, runtime directories and
settings, and a logging daemons.
%if 0%{?stable}
This package was built from the %(c=%version; echo "v${c%.*}-stable") branch of systemd.
%endif

%package libs
Summary:        systemd libraries
License:        LGPL-2.1-or-later AND MIT
Provides:       nss-myhostname = 0.4
Provides:       nss-myhostname%{_isa} = 0.4
Conflicts:      systemd-shared < %{version}-%{release}

%description libs
Libraries for systemd and udev.

%package shared
Summary:        Internal systemd shared library
License:        LGPL-2.1-or-later AND MIT
# in 257.3-6 /usr/lib64/systemd/libsystemd-shared-257.2-14.fc42.so
# was moved from package systemd to systemd-shared.
# Add a conflit to allow downgrades across this change.
Conflicts:      systemd < 257.3-6
Conflicts:      systemd-libs < %{version}-%{release}

%description shared
Internal libraries used by various systemd binaries.

%package pam
Summary:        systemd PAM module
Requires:       systemd = %{version}-%{release}

%description pam
Systemd PAM module registers the session with systemd-logind.

%package rpm-macros
Summary:        Macros that define paths and scriptlets related to systemd
BuildArch:      noarch

%description rpm-macros
Just the definitions of rpm macros.

See
https://docs.fedoraproject.org/en-US/packaging-guidelines/Scriptlets/#_systemd
for information how to use those macros.

%package sysusers
Summary:        systemd-sysusers program
Requires:       systemd-shared%{_isa} = %{version}-%{release}
Conflicts:      systemd-standalone-sysusers
# in 257.3-6 /usr/bin/systemd-sysusers was moved from package systemd
# to systemd-sysusers. Add a conflit to allow downgrades across this change.
Conflicts:      systemd < 257.3-6

%description sysusers
This package contains the systemd-sysusers program.

%package tools
Summary:        systemd command-line tools
License:        LGPL-2.1-or-later
Requires:       systemd-shared%{_isa} = %{version}-%{release}
Recommends:     diffutils
Provides:       /bin/systemctl
Provides:       systemd-repart = %{version}-%{release}
Provides:       systemd-tmpfiles = %{version}-%{release}
Conflicts:      systemd-standalone-repart
Conflicts:      systemd-standalone-tmpfiles
# Older systemd and systemd-udev packages own some of these binaries.
Conflicts:      systemd < %{version}-%{release}
Conflicts:      systemd-udev < %{version}-%{release}

%if %{defined rhel} && 0%{?rhel} <= 10
# systemd-repart loads these libraries at runtime.
Requires:       libblkid.so.1%{?elf_suffix}
Requires:       libfdisk.so.1%{?elf_suffix}
%endif

%description tools
Command-line tools for controlling systemd, managing credentials, preparing
disk images, managing temporary files, and more. They can be installed
without the systemd service manager.

%package devel
Summary:        Development headers for systemd
License:        LGPL-2.1-or-later AND MIT
Requires:       systemd-libs%{_isa} = %{version}-%{release}
Requires(meta): (systemd-rpm-macros = %{version}-%{release} if rpm-build)
Provides:       libudev-devel = %{version}
Provides:       libudev-devel%{_isa} = %{version}

%description devel
Development headers and auxiliary files for developing applications linking
to libudev or libsystemd.

%package udev
Summary: Rule-based device node and kernel event manager
License:        LGPL-2.1-or-later

Requires:       systemd%{_isa} = %{version}-%{release}
Requires(post):   systemd%{_isa} = %{version}-%{release}
Requires(preun):  systemd%{_isa} = %{version}-%{release}
Requires(postun): systemd%{_isa} = %{version}-%{release}
Requires(post): grep
Requires:       kmod >= 18-4

%if %{defined rhel} && 0%{?rhel} <= 10
# Libkmod is used to load modules. Assume that if we need udevd, we certainly
# want to load modules, so make this into a hard dependency here.
Requires:       libkmod.so.2%{?elf_suffix}
Requires:       libkmod.so.2(LIBKMOD_5)%{?elf_bits}
# udev uses libblkid in various builtins so make it a hard dependency.
Requires:       libblkid.so.1%{?elf_suffix}
Requires:       libblkid.so.1(BLKID_2.30)%{?elf_bits}
%endif

Provides:       udev = %{version}
Provides:       udev%{_isa} = %{version}
%if 0%{?fedora} || 0%{?rhel} >= 10
Requires:       (grubby > 8.40-72 if grubby)
%endif
%if 0%{?fedora}
Requires:       (sdubby > 1.0-3 if sdubby)
%endif
# A backport of systemd-timesyncd is shipped as a separate package in EPEL so
# let's make sure we properly handle that.
%if 0%{?rhel}
Conflicts:      systemd-timesyncd < %{version}-%{release}
Obsoletes:      systemd-timesyncd < %{version}-%{release}
Provides:       systemd-timesyncd = %{version}-%{release}
%endif
Conflicts:      systemd-networkd < %{version}-%{release}

%if %{defined rhel} && 0%{?rhel} <= 10
# Libkmod is used to load modules. Assume that if we need udevd, we certainly
# want to load modules, so make this into a hard dependency here.
Requires:       libkmod.so.2%{?elf_suffix}
Requires:       libkmod.so.2(LIBKMOD_5)%{?elf_bits}
# udev uses libblkid in various builtins so make it a hard dependency.
Requires:       libblkid.so.1%{?elf_suffix}
Requires:       libblkid.so.1(BLKID_2.30)%{?elf_bits}
%endif

# https://bugzilla.redhat.com/show_bug.cgi?id=1377733#c9
Suggests:       systemd-bootchart

# v261 handles missing setfont/loadkeys gracefully
Recommends:     kbd

# https://bugzilla.redhat.com/show_bug.cgi?id=1753381
Provides:       u2f-hidraw-policy = 1.0.2-40
Obsoletes:      u2f-hidraw-policy < 1.0.2-40

# Newer versions of those are required to support X11 keycode remapping
Conflicts:      xorg-x11-drv-evdev < 2.11.0
Conflicts:      xorg-x11-drv-libinput < 1.5.0

%if %{with sbin_compat} || "%{_sbindir}" == "%{_bindir}"
# Compat symlinks for Requires in other packages.
# We rely on filesystem to create the symlinks for us.
Requires:       filesystem(unmerged-sbin-symlinks)
Provides:       /usr/sbin/udevadm
%endif

%description udev
This package contains systemd-udev and the rules and hardware database needed to
manage device nodes. This package is necessary on physical machines and in
virtual machines, but not in containers.

This package also provides systemd-timesyncd, a network time protocol daemon.

It also contains tools to manage encrypted home areas and secrets bound to the
machine, and units for automatic partitioning and file system setup.

%package imds
Summary: Client for IMDS cloud metadata services
Requires:       systemd%{_isa} = %{version}-%{release}

%description imds
%{summary}. When this package
is installed, systemd-imds-generator will automatically enable systemd-imds
on supported clouds.

This code should be considered experimental for now.

%package ukify
Summary:        Tool to build Unified Kernel Images
Requires:       systemd-tools = %{noarch_requires_version}

# ukify is noarch, as are the stubs; select the native stubs even if foreign ones are installed.
Requires:       (systemd-boot-unsigned-ia32 if filesystem(x86-32))
Requires:       (systemd-boot-unsigned-x64 if filesystem(x86-64))
Requires:       (systemd-boot-unsigned-aa64 if filesystem(aarch64))
Requires:       (systemd-boot-unsigned-riscv64 if filesystem(riscv64))
Requires:       (systemd-boot-unsigned-loongarch64 if filesystem(loongarch64))
Requires:       python3dist(pefile)
Requires:       python3dist(zstandard)
Requires:       python3dist(cryptography)
%if 0%{?fedora}
Recommends:     python3dist(pillow)
%endif

# for tests
%ifarch riscv64
# 2.42 received support for riscv64 + efi targets
%global binutils_version_req >= 2.42
%endif
BuildRequires:  binutils %{?binutils_version_req}

BuildArch:      noarch

%description ukify
This package provides ukify, a script that combines a kernel image, an initrd,
with a command line, and possibly PCR measurements and other metadata, into a
Unified Kernel Image (UKI).

%if 0%{?want_bootloader}
%package -n systemd-boot-%[%{with obs}?"signed":"unsigned"]-%{efi_arch}
Summary: UEFI boot manager, kernel stub and add-on stub for %{efi_arch} firmware
License: LGPL-2.1-or-later
BuildArch: noarch
AutoReq: no

%if %{with obs}
# OBS signs the loader in place. The same RPM supplies the unsigned stubs.
Provides: systemd-boot-unsigned-%{efi_arch} = %version-%release
Obsoletes: systemd-boot-unsigned-%{efi_arch} < %version-%release
# Older native OBS integration RPMs owned the EFI files themselves.
Conflicts: systemd-boot%{_isa} < %version-%release
Provides: systemd-boot-signed = %version-%release
Provides: systemd-boot-signed%{_isa} = %version-%release
Provides: version(systemd-boot-signed) = %version
Provides: version(systemd-boot-signed)%{_isa} = %version
Obsoletes: systemd-boot-signed < %version-%release
Provides: systemd-boot-%{efi_arch} = %version-%release
%endif
Provides: systemd-boot-unsigned = %version-%release
Provides: systemd-boot-unsigned%{_isa} = %version-%release
Obsoletes: systemd-boot-unsigned < %version-%release
# The old noarch signed RPM also shipped this EFI architecture's stubs.
Obsoletes: systemd-boot-%{efi_arch} < 263~rc1
Provides: version(systemd-boot-unsigned) = %version
Provides: version(systemd-boot-unsigned)%{_isa} = %version

%description -n systemd-boot-%[%{with obs}?"signed":"unsigned"]-%{efi_arch}
This package contains the systemd-boot loader, kernel stub and add-on stub for
%{efi_arch} UEFI firmware. Install systemd-boot to configure the boot manager.

%package boot
Summary: UEFI boot manager, tools and services
Requires: systemd%{_isa} = %{version}-%{release}
Requires: systemd-tools%{_isa} = %{version}-%{release}
# Upgrades from the old signed boot manager need the ESP installer, not just the signed payload.
Provides: systemd-boot-%{efi_arch} = %version-%release
Obsoletes: systemd-boot-%{efi_arch} < 263~rc1
Requires: systemd-boot-unsigned-%{efi_arch} = %{version}-%{release}
# On Fedora the signing SRPM has its own release number.
Requires: systemd-boot-signed-%{efi_arch} = %{version}
Conflicts: systemd-udev < %{version}-%{release}
Conflicts: shim-%{efi_arch} < 16.0
Requires: coreutils
Requires: diffutils
Requires: grep
Requires: rpm
Requires: util-linux
Requires: (efibootmgr >= 18 if shim-%{efi_arch})
Requires: (glibc-common if shim-%{efi_arch})

%description boot
Tools, services and documentation for managing systemd-boot. On EFI systems
with Fedora shim installed and no GRUB EFI package selected, installing this
package configures shim to start the signed systemd-boot loader. A lower
priority Fedora (fallback) entry uses shim to start the fallback loader.
%endif

%package import-keys
Summary:        GPG keys for verifying systemd image imports
BuildArch:      noarch
License:        LGPL-2.1-or-later
# self-obsoletes after package split
Obsoletes:      systemd-container < 262~rc3-2

%description import-keys
GPG keyring used by systemd-importd to verify signatures of downloaded
container and virtual machine images.

%package container
# Name is the same as in Debian
Summary: Tools for containers and VMs
Requires:       systemd%{_isa} = %{version}-%{release}
Requires(post):   systemd%{_isa} = %{version}-%{release}
Requires(preun):  systemd%{_isa} = %{version}-%{release}
Requires(postun): systemd%{_isa} = %{version}-%{release}
Requires:       gnupg2
Recommends:     systemd-import-keys = %{noarch_requires_version}
# For systemd-vmspawn which uses qemu:
Recommends:     qemu-kvm-core
%if 0%{?fedora}
Recommends:     qemu-device-display-virtio-gpu
Recommends:     qemu-device-display-virtio-vga
%endif
# self-obsoletes after package split
Obsoletes:      systemd-container < 262~rc3-2

# Bias the system towards libcurl-minimal if nothing pulls in full libcurl (#1997040)
Suggests:       libcurl-minimal
License:        LGPL-2.1-or-later

%description container
Systemd tools to spawn and manage containers and virtual machines.

This package contains systemd-nspawn, systemd-vmspawn, machinectl,
systemd-machined, and systemd-importd.

%package journal-remote
# Name is the same as in Debian
Summary:        Tools to send journal events over the network
Requires:       systemd%{_isa} = %{version}-%{release}
License:        LGPL-2.1-or-later
Requires:       firewalld-filesystem
Provides:       systemd-journal-gateway = %{version}-%{release}
Provides:       systemd-journal-gateway%{_isa} = %{version}-%{release}
%if %{defined rhel} && 0%{?rhel} <= 10
Requires:       libmicrohttpd.so.12%{?elf_suffix}
Requires:       libcurl.so.4%{?elf_suffix}
%endif
# Bias the system towards libcurl-minimal if nothing pulls in full libcurl (#1997040)
Suggests:       libcurl-minimal

%description journal-remote
Programs to forward journal entries over the network, using encrypted HTTP, and
to write journal files from serialized journal contents.

This package contains systemd-journal-gatewayd, systemd-journal-remote, and
systemd-journal-upload.

%package networkd
Summary:        System daemon that manages network configurations
Requires:       systemd%{_isa} = %{version}-%{release}
%{?fedora:Recommends:     systemd-udev = %{version}-%{release}}
Conflicts:      systemd-udev < %{version}-%{release}
License:        LGPL-2.1-or-later

%description networkd
systemd-networkd is a system service that manages networks. It detects and
configures network devices as they appear, as well as creating virtual network
devices.

%package networkd-defaults
Summary:        Configure network interfaces with networkd by default
Requires:       systemd-networkd = %{noarch_requires_version}
License:        MIT-0
BuildArch:      noarch

%description networkd-defaults
This package contains a set of config files for systemd-networkd that cause it
to configure network interfaces by default. Note that systemd-networkd needs to
enabled for this to have any effect.

%package resolved
Summary:        Network Name Resolution manager
Requires:       systemd%{_isa} = %{version}-%{release}
%if %{defined rhel} && 0%{?rhel} <= 10
Requires:       libidn2.so.0%{?elf_suffix}
Requires:       libidn2.so.0(IDN2_0.0.0)%{?elf_bits}
%endif
Requires(posttrans): grep

%description resolved
systemd-resolved is a system service that provides network name resolution to
local applications. It implements a caching and validating DNS/DNSSEC stub
resolver, as well as an LLMNR and MulticastDNS resolver and responder.

%package oomd-defaults
Summary:        Configuration files for systemd-oomd
Requires:       systemd-udev = %{noarch_requires_version}
License:        LGPL-2.1-or-later
BuildArch:      noarch

%description oomd-defaults
A set of drop-in files for systemd units to enable action from systemd-oomd,
a userspace out-of-memory (OOM) killer.

%package tests
Summary:       Internal unit tests for systemd
Requires:      systemd%{_isa} = %{version}-%{release}
# This dependency is provided transitively. Also add it explicitly to
# appease rpminspect, https://github.com/rpminspect/rpminspect/issues/1231:
Requires:      systemd-libs%{_isa} = %{version}-%{release}
Requires:      python3dist(psutil)

License:       LGPL-2.1-or-later

%description tests
Systemd unit tests used to test the internal implementation after a build.
Different binaries test different parts of the codebase.

%package standalone-repart
Summary:       Standalone systemd-repart binary for use on systems without systemd
Provides:      systemd-repart = %{version}-%{release}
Conflicts:     systemd-tools
Suggests:      coreutils-single
RemovePathPostfixes: .standalone

%description standalone-repart
Standalone systemd-repart binary with no dependencies on the systemd-shared
library or other libraries from systemd-libs. This package conflicts with the
systemd-tools package.

%if %{with report_standalone}
%package standalone-report
Summary:       Standalone systemd-report binaries for use on systems without systemd
Provides:      systemd-report = %{version}-%{release}
Conflicts:     systemd
RemovePathPostfixes: .standalone

%description standalone-report
Standalone systemd-report, systemd-report-basic, systemd-report-sign-plain, …
binaries with no dependencies on the systemd-shared library or other libraries
from systemd-libs. This package conflicts with the main systemd package and
is meant for use on systems without systemd or with older version of it.
%endif

%package standalone-tmpfiles
Summary:       Standalone systemd-tmpfiles binary for use on systems without systemd
Provides:      systemd-tmpfiles = %{version}-%{release}
Conflicts:     systemd-tools
Suggests:      coreutils-single
RemovePathPostfixes: .standalone

%description standalone-tmpfiles
Standalone systemd-tmpfiles binary with no dependencies on the systemd-shared
library or other libraries from systemd-libs. This package conflicts with the
systemd-tools package.

%package standalone-sysusers
Summary:       Standalone systemd-sysusers binary for use on systems without systemd
Provides:      systemd-sysusers = %{version}-%{release}
Suggests:      coreutils-single
RemovePathPostfixes: .standalone

%description standalone-sysusers
Standalone systemd-sysusers binary with no dependencies on the systemd-shared
library or other libraries from systemd-libs. This package conflicts with the
main systemd package and is meant for use on systems without systemd.

%package standalone-shutdown
Summary:       Standalone systemd-shutdown binary for use in exitrds
Provides:      systemd-shutdown = %{version}-%{release}
Conflicts:     systemd
Suggests:      coreutils-single
RemovePathPostfixes: .standalone

%description standalone-shutdown
Standalone systemd-shutdown binary with no dependencies on the systemd-shared
library or other libraries from systemd-libs. This package conflicts with the
main systemd package and is meant for use in exitrds.

%define status %{shrink:
       '**'
       rust=%{?with_rust}%{!?with_rust:0}
       bzip2=%{?with_bzip2}%{!?with_bzip2:0}
       gnutls=%{?with_gnutls}%{!?with_gnutls:0}
       lz4=%{?with_lz4}%{!?with_lz4:0}
       xz=%{?with_xz}%{!?with_xz:0}
       zlib=%{?with_zlib}%{!?with_zlib:0}
       zstd=%{?with_zstd}%{!?with_zstd:0}
       bootstrap=%{?with_bootstrap}%{!?with_bootstrap:0}
       tests=%{?with_tests}%{!?with_tests:0}
       lto=%{?with_lto}%{!?with_lto:0}
       docs=%{?with_docs}%{!?with_docs:0}
       upstream=%{?with_upstream}%{!?with_upstream:0}
       obs=%{?with_obs}%{!?with_obs:0}
       report_standalone=%{?with_report_standalone}%{!?with_report_standalone:0}
       fedora=%{?fedora}
       rhel=%{?rhel}
       _arch=%{_arch}
       '**'}

%prep
# Print varius with's and without's to make it easier to figure out what is going on
echo %{status}

%if %{with obs}
# Recipe files in the OBS build are in a distro-specific dir, as they conflict (e.g. with SUSE ones)
mv %{_sourcedir}/%{name}.fedora/* %{_sourcedir}
%endif

# Automatically figure out the name of the top-level directory.
# TODO: Use %%autosetup -C once we can depend on rpm >= 4.20.
%if %{undefined _build_in_place}
%autosetup -n %(tar -tf %{SOURCE0} 2>/dev/null | head -n1) -p1
%endif

# Disable user lockdown until rpm implements it natively.
# https://github.com/rpm-software-management/rpm/issues/3450
sed -r -i 's/^u!/u/' sysusers.d/*.conf*

# Disable the preset for systemd-coredumd to work with old SELinux policy
sed -r -i '/enable systemd-coredumpd.service/d' presets/90-systemd.preset

%build
echo %{status}

%if 0%{?eln}
%global ntpvendor fedora
%else
%global ntpvendor %(source /etc/os-release; echo ${ID})
%endif
%{!?ntpvendor: echo 'NTP vendor zone is not set!'; exit 1}

VMLINUX_H_PATH=''

%if 0%{?have_bpf}

%global find_vmlinux_h %{expand:
import functools, glob, subprocess
def cmp(a, b):
  c = subprocess.call(["rpmdev-vercmp", a, b], stdout=subprocess.DEVNULL)
  return {0:0, 11:+1, 12:-1}[c]
choices = list(glob.glob("/usr/src/kernels/*/vmlinux.h"))
assert choices
print(max(choices, key=functools.cmp_to_key(cmp)))
}

# The build fails on ppc64le with
# "GCC error "Must specify a BPF target arch via __TARGET_ARCH_xxx".
# TODO: Remove this when libbpf checks for __powerpc64__ macro.
%ifnarch ppc64le
VMLINUX_H_PATH=$(%python3 -c '%find_vmlinux_h')
%endif
%endif

CONFIGURE_OPTS=(
        -Dmode=release
        -Dslow-tests=true
        -Dntp-servers='0.%{ntpvendor}.pool.ntp.org 1.%{ntpvendor}.pool.ntp.org 2.%{ntpvendor}.pool.ntp.org 3.%{ntpvendor}.pool.ntp.org'
        -Ddns-servers=
        -Dservice-watchdog=
        -Ddev-kvm-mode=0666
        -Dkmod=enabled
        -Dxkbcommon=enabled
        -Dblkid=enabled
        -Dfdisk=enabled
        -Dseccomp=enabled
        -Dima=true
        -Dselinux=enabled
        -Dbpf-framework=%[0%{?have_bpf}?"enabled":"disabled"]
        -Dvmlinux-h=%[0%{?have_bpf}?"auto":"disabled"]
        -Dvmlinux-h-path="$VMLINUX_H_PATH"
        -Dapparmor=disabled
        -Dpolkit=enabled
        -Drust=%[%{with rust}?"enabled":"disabled"]
        -Dxz=%[%{with xz}?"enabled":"disabled"]
        -Dzlib=%[%{with zlib}?"enabled":"disabled"]
        -Dbzip2=%[%{with bzip2}?"enabled":"disabled"]
        -Dlz4=%[%{with lz4}?"enabled":"disabled"]
        -Dzstd=%[%{with zstd}?"enabled":"disabled"]
        -Dpam=enabled
        -Dacl=enabled
        -Dsmack=true
        -Dopenssl=enabled
        -Dp11kit=enabled
        -Dgcrypt=disabled
        -Daudit=enabled
        -Delfutils=enabled
        -Dlibcryptsetup=%[%{with bootstrap}?"disabled":"enabled"]
        -Drepart=enabled
        -Dpwquality=enabled
        -Dqrencode=%[%{defined rhel}?"disabled":"enabled"]
        -Dgnutls=%[%{with gnutls}?"enabled":"disabled"]
        -Dmicrohttpd=enabled
        -Dvmspawn=enabled
        -Dlibidn2=enabled
        -Dlibcurl=enabled
        -Dlibfido2=enabled
        -Dxenctrl=%[0%{?have_xen}?"enabled":"disabled"]
        -Defi=true
        -Defi-secondary-arch=disabled
        -Dsysupdate=enabled
        -Dsysupdated=enabled
        -Dtpm=true
        -Dtpm2=enabled
        -Dhwdb=true
        -Dsysusers=true
        -Dstandalone-binaries=true
        -Ddefault-kill-user-processes=false
        -Dfirst-boot-full-preset=true
        -Ddefault-network=true
        -Dtests=unsafe
        -Dinstall-tests=true
        -Dnobody-user=nobody
        -Dnobody-group=nobody
        -Dcompat-mutable-uid-boundaries=true
        -Dsplit-bin=true
        -Db_ndebug=false
        -Dman=%[%{with docs}?"enabled":"disabled"]
        -Dversion-tag=%{version}%[%{without upstream}?"-%{release}":""]
        # https://bugzilla.redhat.com/show_bug.cgi?id=1906010
        -Dshared-lib-tag=%{version_no_tilde}%[%{without upstream}?"-%{release}":""]
        -Dlink-executor-shared=false
        -Dfallback-hostname="localhost"
        -Ddefault-dnssec=no
        -Ddefault-dns-over-tls=no
        # https://bugzilla.redhat.com/show_bug.cgi?id=1867830
        -Ddefault-mdns=no
        -Ddefault-llmnr=resolve
        # https://bugzilla.redhat.com/show_bug.cgi?id=2028169
        -Dstatus-unit-format-default=combined
%if 0%{?fedora}
        # https://fedoraproject.org/wiki/Changes/Shorter_Shutdown_Timer
        -Ddefault-timeout-sec=45
        -Ddefault-user-timeout-sec=45
%endif
        -Dconfigfiledir=/usr/lib
        -Doomd=true

        -Dadm-gid=4
        -Dtty-gid=5
        -Ddisk-gid=6
        -Dlp-gid=7
        -Dkmem-gid=9
        -Dwheel-gid=10
        -Dcdrom-gid=11
        -Ddialout-gid=18
        -Dutmp-gid=22
        -Dtape-gid=33
        -Dkvm-gid=36
        -Dvideo-gid=39
        -Daudio-gid=63
        -Dusers-gid=100
        -Dinput-gid=104
        -Drender-gid=105
        -Dsgx-gid=106
        -Dsystemd-journal-gid=190
        -Dsystemd-network-uid=192
        -Dsystemd-resolve-uid=193
        # -Dsystemd-timesync-uid=, not set yet

        # Make sure we use the original paths to maintain compatibility
        # with unmerged systems
        -Dquotaon-path=/usr/sbin/quotaon
        -Dquotacheck-path=/usr/sbin/quotacheck
        -Dkmod-path=/usr/bin/kmod
        -Dkexec-path=/usr/sbin/kexec
        -Dsulogin-path=/usr/sbin/sulogin
        -Dmount-path=/usr/bin/mount
        -Dumount-path=/usr/bin/umount
        -Dloadkeys-path=/usr/bin/loadkeys
        -Dsetfont-path=/usr/bin/setfont
        -Dnologin-path=/usr/sbin/nologin

        # For now, let's build the bootloader in the same places where we
        # built with gnu-efi. Later on, we might want to extend coverage, but
        # considering that that support is untested, let's not do this now.
        -Dbootloader=%[%{?want_bootloader}?"enabled":"disabled"]
        -Dukify=enabled
%if 0%{?want_bootloader} && %{with obs}
        -Dsbat-distro-url=https://github.com/systemd/systemd
        -Dsbat-distro=upstream
        -Dsbat-distro-summary='Upstream build from git'
        -Defi-stub-extra-sections=500
        -Defi-addon-extra-sections=100
%endif
)

%if %{without lto}
%global _lto_cflags %nil
%endif

{ %meson "${CONFIGURE_OPTS[@]}" %{?meson_extra_configure_options} ; }

%meson_build

# If dynamic spec generation is available, directly pick up the triggers
# from the build directory for upstream builds.
%if %{with upstream} && (0%{?fedora} >= 41 || 0%{?rhel} >= 11)
# Include the triggers
cp %{_vpath_builddir}/src/rpm/triggers.systemd.sh %{specpartsdir}/triggers.specpart
%else
new_triggers=%{_vpath_builddir}/src/rpm/triggers.systemd.sh
if ! diff -u %{SOURCE1} ${new_triggers}; then
   echo -e "\n\n\nWARNING: triggers.systemd in Source1 is different!"
   echo -e "      cp $PWD/${new_triggers} %{SOURCE1}\n\n\n"
   sleep 5
fi
%endif

sed -r 's|/system/|/user/|g' %{SOURCE16} >10-timeout-abort.conf.user

%install
%meson_install

# udev links
%if !%{with sbin_compat} && "%{_sbindir}" != "%{_bindir}"
mkdir -p %{buildroot}/%{_sbindir}
ln -sf ../bin/udevadm %{buildroot}%{_sbindir}/udevadm
%endif

# Compatiblity and documentation files
touch %{buildroot}/etc/crypttab
chmod 600 %{buildroot}/etc/crypttab

# Config files that were moved under /usr.
# We need to %ghost them so that they are not removed on upgrades.
touch %{buildroot}/etc/systemd/coredump.conf \
      %{buildroot}/etc/systemd/homed.conf \
      %{buildroot}/etc/systemd/journald.conf \
      %{buildroot}/etc/systemd/journal-remote.conf \
      %{buildroot}/etc/systemd/journal-upload.conf \
      %{buildroot}/etc/systemd/logind.conf \
      %{buildroot}/etc/systemd/networkd.conf \
      %{buildroot}/etc/systemd/oomd.conf \
      %{buildroot}/etc/systemd/pstore.conf \
      %{buildroot}/etc/systemd/resolved.conf \
      %{buildroot}/etc/systemd/sleep.conf \
      %{buildroot}/etc/systemd/system.conf \
      %{buildroot}/etc/systemd/timesyncd.conf \
      %{buildroot}/etc/systemd/user.conf \
      %{buildroot}/etc/udev/udev.conf \
      %{buildroot}/etc/udev/iocost.conf

# /etc/initab
install -Dm0644 -t %{buildroot}/etc/ %{SOURCE6}

# /etc/sysctl.conf compat
install -Dm0644 %{SOURCE7} %{buildroot}/etc/sysctl.conf
ln -s ../sysctl.conf %{buildroot}/etc/sysctl.d/99-sysctl.conf

# Make sure these directories are properly owned
mkdir -p %{buildroot}%{system_unit_dir}/basic.target.wants
mkdir -p %{buildroot}%{system_unit_dir}/default.target.wants
mkdir -p %{buildroot}%{system_unit_dir}/dbus.target.wants
mkdir -p %{buildroot}%{system_unit_dir}/syslog.target.wants
mkdir -p %{buildroot}/run
mkdir -p %{buildroot}%{_localstatedir}/log
touch %{buildroot}%{_localstatedir}/log/lastlog
chmod 0664 %{buildroot}%{_localstatedir}/log/lastlog
touch %{buildroot}/run/utmp
touch %{buildroot}%{_localstatedir}/log/{w,b}tmp

# Make sure the user generators dir exists too
mkdir -p %{buildroot}%{pkgdir}/system-generators
mkdir -p %{buildroot}%{pkgdir}/user-generators

# Create new-style configuration files so that we can ghost-own them
touch %{buildroot}%{_sysconfdir}/hostname
touch %{buildroot}%{_sysconfdir}/vconsole.conf
touch %{buildroot}%{_sysconfdir}/locale.conf
touch %{buildroot}%{_sysconfdir}/machine-id
touch %{buildroot}%{_sysconfdir}/machine-info
touch %{buildroot}%{_sysconfdir}/localtime
mkdir -p %{buildroot}%{_sysconfdir}/X11/xorg.conf.d
touch %{buildroot}%{_sysconfdir}/X11/xorg.conf.d/00-keyboard.conf
install -d -m 0700 %{buildroot}%{_sysconfdir}/userdb

# Make sure the shutdown/sleep drop-in dirs exist
mkdir -p %{buildroot}%{pkgdir}/system-shutdown/
mkdir -p %{buildroot}%{pkgdir}/system-sleep/

# Make sure directories in /var exist
mkdir -p %{buildroot}%{_localstatedir}/lib/systemd/coredump
mkdir -p %{buildroot}%{_localstatedir}/lib/systemd/catalog
mkdir -p %{buildroot}%{_localstatedir}/lib/systemd/backlight
mkdir -p %{buildroot}%{_localstatedir}/lib/systemd/rfkill
mkdir -p %{buildroot}%{_localstatedir}/lib/systemd/linger
mkdir -p %{buildroot}%{_localstatedir}/lib/private
mkdir -p %{buildroot}%{_localstatedir}/log/private
mkdir -p %{buildroot}%{_localstatedir}/cache/private
mkdir -p %{buildroot}%{_localstatedir}/lib/private/systemd/journal-upload
mkdir -p %{buildroot}%{_localstatedir}/lib/systemd/timesync
ln -s ../private/systemd/journal-upload %{buildroot}%{_localstatedir}/lib/systemd/journal-upload
mkdir -p %{buildroot}%{_localstatedir}/log/journal
touch %{buildroot}%{_localstatedir}/lib/systemd/catalog/database
touch %{buildroot}%{_sysconfdir}/udev/hwdb.bin
touch %{buildroot}%{_localstatedir}/lib/systemd/random-seed
touch %{buildroot}%{_localstatedir}/lib/systemd/timesync/clock
touch %{buildroot}%{_localstatedir}/lib/private/systemd/journal-upload/state

# Install yum protection config. Old location in /etc.
mkdir -p %{buildroot}/etc/dnf/protected.d/
cat >%{buildroot}/etc/dnf/protected.d/systemd.conf <<EOF
systemd
systemd-udev
EOF
# Install dnf5 protection config. New location under /usr.
mkdir -p %{buildroot}/usr/share/dnf5/libdnf.conf.d/
cat >%{buildroot}/usr/share/dnf5/libdnf.conf.d/protect-systemd.conf <<EOF
[main]
protected_packages = systemd, systemd-udev
EOF

install -Dm0644 -t %{buildroot}/usr/lib/firewalld/services/ %{SOURCE8} %{SOURCE9}

# Install kernel hardening file. Disabled by default.
install -Dm0644 -t %{buildroot}%{_pkgdocdir}/ %{SOURCE19}

# https://bugzilla.redhat.com/show_bug.cgi?id=1378974
install -Dm0644 -t %{buildroot}%{system_unit_dir}/systemd-udev-trigger.service.d/ %{SOURCE11}

install -Dm0644 %{SOURCE13} %{buildroot}%{_prefix}/lib/systemd/.abignore

# systemd-oomd default configuration
install -Dm0644 -t %{buildroot}%{_prefix}/lib/systemd/oomd.conf.d/ %{SOURCE14}
install -Dm0644 -t %{buildroot}%{system_unit_dir}/system.slice.d/ %{SOURCE15}
install -Dm0644 -t %{buildroot}%{user_unit_dir}/slice.d/ %{SOURCE15}
install -Dm0644 -t %{buildroot}%{user_unit_dir}/app.slice.d/ %{SOURCE27}
%if 0%{?fedora}
# https://fedoraproject.org/wiki/Changes/Shorter_Shutdown_Timer
install -Dm0644 -t %{buildroot}%{system_unit_dir}/service.d/ %{SOURCE16}
install -Dm0644 10-timeout-abort.conf.user %{buildroot}%{user_unit_dir}/service.d/10-timeout-abort.conf
%endif

# https://fedoraproject.org/wiki/Changes/IncreaseVmMaxMapCount
install -Dm0644 -t %{buildroot}%{_prefix}/lib/sysctl.d/ %{SOURCE17}

# As requested in https://bugzilla.redhat.com/show_bug.cgi?id=1738828.
# Test results are that bfq seems to behave better and more consistently on
# typical hardware. The kernel does not have a configuration option to set the
# default scheduler, and it currently needs to be set by userspace.
install -Dm0644 -t %{buildroot}%{_prefix}/lib/udev/rules.d/ %{SOURCE18}

sed -i 's|#!/usr/bin/env python3|#!%{__python3}|' %{buildroot}/usr/lib/systemd/tests/run-unit-tests.py

%if 0%{?fedora} >= 42 || 0%{?rhel} >= 11
install -m 0644 -D %{SOURCE21} %{buildroot}%{_rpmconfigdir}/macros.d/macros.sysusers
%else
install -m 0644 -D %{SOURCE20} %{buildroot}%{_rpmconfigdir}/macros.d/macros.sysusers
# Use rpm's own sysusers provides where available
%if ! (0%{?fedora} >= 39 || 0%{?rhel} >= 10)
install -m 0644 -D -t %{buildroot}%{_rpmconfigdir}/fileattrs/ %{SOURCE22}
install -m 0755 -D -t %{buildroot}%{_rpmconfigdir}/ %{SOURCE23}
%endif
install -m 0755 -D -t %{buildroot}%{_rpmconfigdir}/ %{SOURCE24}
%endif

# https://bugzilla.redhat.com/show_bug.cgi?id=2107754
install -Dm0644 -t %{buildroot}%{_prefix}/lib/systemd/network/ %{SOURCE25}

%if 0%{?fedora} || 0%{?rhel} >= 10
ln -s --relative %{buildroot}%{_bindir}/kernel-install %{buildroot}%{_sbindir}/installkernel
%endif

%if %{with sbin_compat} || "%{_sbindir}" == "%{_bindir}"
# Systemd has the split-sbin option which is also used to select the directory
# for alias symlinks. We need to keep split-sbin=true for now, to support
# unmerged systems. Move the symlinks here instead.
mv -v %{buildroot}/usr/sbin/* %{buildroot}%{_bindir}/
%endif

%if 0%{?fedora} >= 41 || 0%{?rhel} >= 11
%if %{without upstream}
# This requires https://pagure.io/setup/pull-request/50
# and https://src.fedoraproject.org/rpms/setup/pull-request/10.
# We skip this on upstream builds so that new users and groups
# can be added without breaking the build.
%if 0%{?fedora} >= 43 || 0%{?rhel} >= 11
IGNORED=empower \
  %{python3} %{SOURCE4} /usr/lib/sysusers.d/setup.conf %{buildroot}/usr/lib/sysusers.d/basic.conf
%else
%{python3} %{SOURCE4} /usr/lib/sysusers.d/20-setup-{users,groups}.conf %{buildroot}/usr/lib/sysusers.d/basic.conf
%endif
%endif
sed -n -r -i '1,7p; /can .do.|empower/p' %{buildroot}/usr/lib/sysusers.d/basic.conf
%endif

# Disable sshd_config.d/20-systemd-userdb.conf for now.
# This option may override an existing AuthorizedKeysCommand setting
# (or be ineffective, depending on the order of configuration).
# See https://github.com/systemd/systemd/issues/33648.
rm %{buildroot}/etc/ssh/sshd_config.d/20-systemd-userdb.conf
mv %{buildroot}/usr/lib/tmpfiles.d/20-systemd-userdb.conf{,.example}

install -m 0644 -t %{buildroot}%{_prefix}/lib/pam.d/ %{SOURCE26}

%find_lang %{name}

%if 0%{?want_bootloader}
install -Dm0755 %{SOURCE28} %{buildroot}%{pkgdir}/systemd-boot-install
install -d %{buildroot}%{_prefix}/lib/efi/systemd-boot/%{version}-%{release}/EFI/{systemd,%{efi_vendor}}
printf '%s,\n' '\EFI\systemd\systemd-boot%{efi_arch}.efi' |
    iconv -f ASCII -t UTF-16LE > %{buildroot}%{_prefix}/lib/efi/systemd-boot/%{version}-%{release}/EFI/%{efi_vendor}/options.csv
install -Dm0644 -t %{buildroot}%{_licensedir}/systemd-boot-%[%{with obs}?"signed":"unsigned"]-%{efi_arch} LICENSE.LGPL2.1
%if %{with obs}
BRP_PESIGN_FILES=%{pkgdir}/boot/efi/systemd-boot%{efi_arch}.efi BRP_PESIGN_PACKAGES=systemd-boot-signed-%{efi_arch} /usr/lib/rpm/brp-suse.d/brp-99-pesign
%endif
%endif

# Split files in build root into rpms
python3 %{SOURCE2} %buildroot %{!?want_bootloader:--no-bootloader}

%check
%if %{with tests}
meson test -C %{_vpath_builddir} -t 6 --print-errorlogs
%endif

%if %{with lto}
# Make sure that LTO is effective at removing unused code. When compiled
# without LTO, we end up with all of libbasic_static.a in libsystemd.so.
# For example, all the configuration stuff is not needed for libsystemd.so.
# Make sure it is gone.
(! strings %{buildroot}%{_libdir}/libsystemd.so | grep Config)
%endif

#############################################################################################

%if %{without upstream} || (0%{?fedora} < 41 && 0%{?rhel} < 11)
%include %{SOURCE1}
%endif

# This macro is newly added upstream so we can't rely on it being always being available
# in the systemd-rpm-macros yet so we define it ourselves.
%global systemd_posttrans_with_restart() \
%{expand:%%{?__systemd_someargs_%#:%%__systemd_someargs_%# systemd_posttrans_with_restart}} \
if [ $1 -ge 2 ] && [ -x "/usr/lib/systemd/systemd-update-helper" ]; then \
    # Package upgrade, not install \
    /usr/lib/systemd/systemd-update-helper mark-restart-system-units %* || : \
fi \
%{nil}

%post
systemd-machine-id-setup &>/dev/null || :

# This is for upgrades from previous versions before getty@.service needed to be enabled
[ $1 -gt 1 ] && systemctl is-enabled getty@tty1.service &>/dev/null && \
    touch %{_localstatedir}/lib/rpm-state/systemd-getty-was-active || :

[ $1 -eq 1 ] || exit 0

# create /var/log/journal only on initial installation,
# and only if it's writable (it won't be in rpm-ostree).
[ -w %{_localstatedir} ] && mkdir -p %{_localstatedir}/log/journal

[ -w %{_localstatedir} ] && journalctl --update-catalog || :
systemd-sysusers || :
systemd-tmpfiles --create &>/dev/null || :

# We reset the enablement of all services upon initial installation
# https://bugzilla.redhat.com/show_bug.cgi?id=1118740#c23
# This will fix up enablement of any preset services that got installed
# before systemd due to rpm ordering problems:
# https://bugzilla.redhat.com/show_bug.cgi?id=1647172.
# We also do this for user units, see
# https://fedoraproject.org/wiki/Changes/Systemd_presets_for_user_units.
systemctl preset-all &>/dev/null || :
systemctl --global preset-all &>/dev/null || :

%posttrans
if [ $1 -ge 2 ]; then
  [ -w %{_localstatedir} ] && journalctl --update-catalog || :

  systemctl daemon-reexec || :

  systemd-tmpfiles --create &>/dev/null || :

  rm -f %{_localstatedir}/lib/rpm-state/systemd-getty-was-active || :
fi

%systemd_posttrans_with_restart systemd-timedated.service systemd-hostnamed.service systemd-journald.service systemd-localed.service systemd-userdbd.service

# FIXME: systemd-logind.service is excluded (https://github.com/systemd/systemd/pull/17558)

# This is the expanded form of %%systemd_user_daemon_reexec. We
# can't use the macro because we define it ourselves.
if [ $1 -ge 2 ] && [ -x "/usr/lib/systemd/systemd-update-helper" ]; then
    # Package upgrade, not uninstall
    /usr/lib/systemd/systemd-update-helper user-reexec || :
fi

%triggerun -- systemd < 256
# This is for upgrades from previous versions before systemd restart was moved to %%postun
systemctl daemon-reexec || :

%triggerpostun -- systemd < 260~rc1
if [ -f %{_localstatedir}/lib/rpm-state/systemd-getty-was-active ]; then
    systemctl --no-reload enable getty@.service || :
fi

%if 0%{?want_bootloader}
%global boot_services %{shrink:
                         systemd-bless-boot.service
                         systemd-boot-random-seed.service
                         systemd-boot-update.service
                         systemd-bootctl.socket
                         systemd-bootctl@.service
                      }

%post boot
%systemd_post %boot_services

%preun boot
%systemd_preun %boot_services

# Also runs on installation of this package when the EFI payloads already exist.
%transfiletriggerin boot -- %{pkgdir}/boot/efi/ %{_prefix}/lib/efi/shim/
%{pkgdir}/systemd-boot-install %{efi_arch} %{efi_vendor} %{_prefix}/lib/efi/systemd-boot/%{version}-%{release}/EFI %{pkgdir}/boot/efi/systemd-boot%{efi_arch}.efi%[%{with obs}?"":".signed"]
%endif

%global udev_services %{shrink:
                        cryptsetup-pre.target
                        cryptsetup.target
                        getty@.service
                        hibernate.target
                        hybrid-sleep.target
                        initrd-cleanup.service
                        initrd-fs.target
                        initrd-parse-etc.service
                        initrd-root-device.target
                        initrd-root-fs.target
                        initrd-switch-root.service
                        initrd-switch-root.target
                        initrd-udevadm-cleanup-db.service
                        initrd-usr-fs.target
                        initrd.target
                        integritysetup-pre.target
                        integritysetup.target
                        kmod-static-nodes.service
                        proc-sys-fs-binfmt_misc.automount
                        proc-sys-fs-binfmt_misc.mount
                        quotaon-root.service
                        quotaon@.service
                        remote-cryptsetup.target
                        remote-veritysetup.target
                        sleep.target
                        suspend-then-hibernate.target
                        suspend.target
                        system-systemd\\\\x2dcryptsetup.slice
                        system-systemd\\\\x2dveritysetup.slice
                        systemd-backlight@.service
                        systemd-binfmt.service
                        systemd-bsod.service
                        systemd-coredump.socket
                        systemd-coredump@.service
                        systemd-fsck-root.service
                        systemd-fsck@.service
                        systemd-growfs-root.service
                        systemd-growfs@.service
                        systemd-hibernate-clear.service
                        systemd-hibernate-resume.service
                        systemd-hibernate.service
                        systemd-homed-activate.service
                        systemd-homed-firstboot.service
                        systemd-homed.service
                        systemd-hwdb-update.service
                        systemd-hybrid-sleep.service
                        systemd-modules-load.service
                        systemd-network-generator.service
                        systemd-oomd.service
                        systemd-oomd.socket
                        systemd-pcrextend.socket
                        systemd-pcrextend@.service
                        systemd-pcrfs-root.service
                        systemd-pcrfs@.service
                        systemd-pcrlock-file-system.service
                        systemd-pcrlock-firmware-code.service
                        systemd-pcrlock-firmware-config.service
                        systemd-pcrlock-machine-id.service
                        systemd-pcrlock-make-policy.service
                        systemd-pcrlock-secureboot-authority.service
                        systemd-pcrlock-secureboot-policy.service
                        systemd-pcrlock.socket
                        systemd-pcrlock@.service
                        systemd-pcrmachine.service
                        systemd-pcrosseparator.service
                        systemd-pcrphase-initrd.service
                        systemd-pcrphase-sysinit.service
                        systemd-pcrphase.service
                        systemd-pstore.service
                        systemd-quotacheck-root.service
                        systemd-quotacheck@.service
                        systemd-random-seed.service
                        systemd-remount-fs.service
                        systemd-repart.service
                        systemd-rfkill.service
                        systemd-rfkill.socket
                        systemd-suspend-then-hibernate.service
                        systemd-suspend.service
                        systemd-sysctl.service
                        systemd-timesyncd.service
                        systemd-tmpfiles-clean.service
                        systemd-tmpfiles-setup-dev-early.service
                        systemd-tmpfiles-setup-dev.service
                        systemd-udev-load-credentials.service
                        systemd-udev-settle.service
                        systemd-udev-trigger.service
                        systemd-udevd-control.socket
                        systemd-udevd-kernel.socket
                        systemd-udevd.service
                        systemd-vconsole-setup.service
                        systemd-volatile-root.service
                        veritysetup-pre.target
                        veritysetup.target
                       }

%post udev
systemd-hwdb update &>/dev/null

%systemd_post %udev_services

# Try to save the random seed, but don't complain if /dev/urandom is unavailable
/usr/lib/systemd/systemd-random-seed save 2>&1 | \
    grep -v 'Failed to open /dev/urandom' || :

%preun udev
%systemd_preun %udev_services

%posttrans udev
# Restart some services.
# Others are either oneshot services, or sockets, and restarting them causes issues (#1378974)
%systemd_posttrans_with_restart systemd-udevd.service systemd-timesyncd.service systemd-homed.service systemd-oomd.service systemd-portabled.service

%posttrans container
%systemd_posttrans_with_restart systemd-portabled.service

%global journal_remote_units_restart systemd-journal-gatewayd.service systemd-journal-remote.service systemd-journal-upload.service
%global journal_remote_units_norestart systemd-journal-gatewayd.socket systemd-journal-remote.socket
%post journal-remote
%systemd_post %journal_remote_units_restart %journal_remote_units_norestart
%firewalld_reload

%preun journal-remote
%systemd_preun %journal_remote_units_restart %journal_remote_units_norestart
if [ $1 -eq 1 ] ; then
    if [ -f %{_localstatedir}/lib/systemd/journal-upload/state -a ! -L %{_localstatedir}/lib/systemd/journal-upload ] ; then
        mkdir -p %{_localstatedir}/lib/private/systemd/journal-upload
        mv %{_localstatedir}/lib/systemd/journal-upload/state %{_localstatedir}/lib/private/systemd/journal-upload/.
        rmdir %{_localstatedir}/lib/systemd/journal-upload || :
    fi
fi

%posttrans journal-remote
%systemd_posttrans_with_restart %journal_remote_units_restart
%firewalld_reload

%global networkd_services %{shrink:
                            systemd-networkd.service
                            systemd-networkd.socket
                            systemd-networkd-varlink.socket
                            systemd-networkd-wait-online.service
                            systemd-network-generator.service
                            systemd-networkd-persistent-storage.service
                           }

%post networkd
%systemd_post %networkd_services

%preun networkd
%systemd_preun %networkd_services

%posttrans networkd
%systemd_posttrans_with_restart systemd-networkd.service

%post resolved
[ $1 -eq 1 ] || exit 0
# Initial installation

touch %{_localstatedir}/lib/rpm-state/systemd-resolved.initial-installation

# Related to https://bugzilla.redhat.com/show_bug.cgi?id=1943263
if ls /usr/lib/systemd/libsystemd-shared-24[0-8].so &>/dev/null; then
    echo "Skipping presets for systemd-resolved.service, seems we are upgrading from old systemd."
    exit 0
fi

%systemd_post systemd-resolved.service

%preun resolved
%systemd_preun systemd-resolved.service
if [ $1 -eq 0 ] ; then
        if [ -L /etc/resolv.conf ] && \
            realpath /etc/resolv.conf | grep ^/run/systemd/resolve/; then
                rm -f /etc/resolv.conf # no longer useful
                # if network manager is enabled, move to it instead
                [ -f /run/NetworkManager/resolv.conf ] && \
                systemctl -q is-enabled NetworkManager.service &>/dev/null && \
                    ln -fsv ../run/NetworkManager/resolv.conf /etc/resolv.conf
        fi
fi

%posttrans resolved
%systemd_posttrans_with_restart systemd-resolved.service
[ -e %{_localstatedir}/lib/rpm-state/systemd-resolved.initial-installation ] || exit 0
rm %{_localstatedir}/lib/rpm-state/systemd-resolved.initial-installation
# Initial installation

# Create /etc/resolv.conf symlink.
# (https://bugzilla.redhat.com/show_bug.cgi?id=1873856)
#
# We would also create it using tmpfiles, but let's do this here too
# before NetworkManager gets a chance. (systemd-tmpfiles invocation
# above does not do this, because the line is marked with ! and
# tmpfiles is invoked without --boot in the scriptlet.)
#
# *Create* the symlink if nothing is present yet.
# (https://bugzilla.redhat.com/show_bug.cgi?id=2032085)
#
# *Override* the symlink if systemd is running. Don't do it if systemd
# is not running, because that will immediately break DNS resolution,
# since systemd-resolved is also not running
# (https://bugzilla.redhat.com/show_bug.cgi?id=1891847).
#
# Also don't create the symlink to the stub when the stub is disabled (#1891847 again).
if systemctl -q is-enabled systemd-resolved.service &>/dev/null &&
   ! systemd-analyze cat-config systemd/resolved.conf 2>/dev/null |
        grep -iqE '^DNSStubListener\s*=\s*(no?|false|0|off)\s*$'; then

  if ! test -e /etc/resolv.conf && ! test -L /etc/resolv.conf; then
    ln -sv ../run/systemd/resolve/stub-resolv.conf /etc/resolv.conf || :
  elif test -d /run/systemd/system/ &&
     ! mountpoint /etc/resolv.conf &>/dev/null; then
    ln -fsv ../run/systemd/resolve/stub-resolv.conf /etc/resolv.conf || :
  fi
fi

%global _docdir_fmt %{name}

%files -f %{name}.lang -f .file-list-main
%exclude %{_pkgdocdir}/LICENSE*
# Only the licenses texts for the licenses in License line are included.
%license LICENSE.GPL2
%license LICENSE.LGPL2.1
%license LICENSES/MIT.txt
%ghost %dir %attr(0755,-,-) /etc/systemd/system/basic.target.wants
%ghost %dir %attr(0755,-,-) /etc/systemd/system/bluetooth.target.wants
%ghost %dir %attr(0755,-,-) /etc/systemd/system/default.target.wants
%ghost %dir %attr(0755,-,-) /etc/systemd/system/getty.target.wants
%ghost %dir %attr(0755,-,-) /etc/systemd/system/graphical.target.wants
%ghost %dir %attr(0755,-,-) /etc/systemd/system/local-fs.target.wants
%ghost %dir %attr(0755,-,-) /etc/systemd/system/machines.target.wants
%ghost %dir %attr(0755,-,-) /etc/systemd/system/multi-user.target.wants
%ghost %dir %attr(0755,-,-) /etc/systemd/system/network-online.target.wants
%ghost %dir %attr(0755,-,-) /etc/systemd/system/printer.target.wants
%ghost %dir %attr(0755,-,-) /etc/systemd/system/remote-fs.target.wants
%ghost %dir %attr(0755,-,-) /etc/systemd/system/sockets.target.wants
%ghost %dir %attr(0755,-,-) /etc/systemd/system/sysinit.target.wants
%ghost %dir %attr(0755,-,-) /etc/systemd/system/system-update.target.wants
%ghost %dir %attr(0755,-,-) /etc/systemd/system/timers.target.wants
%ghost %dir %attr(0700,-,-) /var/lib/portables
%ghost %dir %attr(0755,-,-) /var/lib/rpm-state/systemd

%files libs -f .file-list-libs
%license LICENSE.LGPL2.1

%files shared -f .file-list-shared
%license LICENSE.LGPL2.1
%license LICENSES/MIT.txt

%files pam -f .file-list-pam

%files rpm-macros -f .file-list-rpm-macros

%files sysusers -f .file-list-sysusers

%files tools -f .file-list-tools
%license LICENSE.LGPL2.1
%dir %{pkgdir}

%files resolved -f .file-list-resolve

%files devel -f .file-list-devel

%files imds -f .file-list-imds

%files udev -f .file-list-udev

%files ukify -f .file-list-ukify
%if 0%{?want_bootloader}
%files boot -f .file-list-boot
%ghost %{_prefix}/lib/efi/systemd-boot/%{version}-%{release}/EFI/systemd/systemd-boot%{efi_arch}.efi

%files -n systemd-boot-%[%{with obs}?"signed":"unsigned"]-%{efi_arch}
%license %{_licensedir}/systemd-boot-%[%{with obs}?"signed":"unsigned"]-%{efi_arch}/
%dir %{pkgdir}
%dir %{pkgdir}/boot
%dir %{pkgdir}/boot/efi
%{pkgdir}/boot/efi/systemd-boot%{efi_arch}.efi
%{pkgdir}/boot/efi/linux%{efi_arch}.efi.stub
%{pkgdir}/boot/efi/addon%{efi_arch}.efi.stub
%endif

%files import-keys -f .file-list-import-keys

%files container -f .file-list-container
%ghost %dir %attr(0700,-,-) /var/lib/machines

%files journal-remote -f .file-list-remote

%files networkd -f .file-list-networkd

%files networkd-defaults -f .file-list-networkd-defaults

%files oomd-defaults -f .file-list-oomd-defaults

%files tests -f .file-list-tests

%files standalone-repart -f .file-list-standalone-repart

%if %{with report_standalone}
%files standalone-report -f .file-list-standalone-report
%endif

%files standalone-tmpfiles -f .file-list-standalone-tmpfiles

%files standalone-sysusers -f .file-list-standalone-sysusers

%files standalone-shutdown -f .file-list-standalone-shutdown

%clean
rm -rf \
    $RPM_BUILD_ROOT \
    10-timeout-abort.conf.user \
    .file-list-* \
    %{name}.lang \
    debugfiles.list \
    debuglinks.list \
    debugsourcefiles.list \
    debugsources.list \
    elfbins.list

%changelog
%autochangelog
