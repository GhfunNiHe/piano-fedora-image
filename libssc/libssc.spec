%global debug_package %{nil}

Name:           libssc
Version:        0.4.4
Release:        2%{?dist}
Summary:        Qualcomm Sensor Core userspace library
License:        GPL-3.0-or-later
URL:            https://codeberg.org/DylanVanAssche/libssc
Source0:        https://codeberg.org/DylanVanAssche/libssc/archive/54dd13e36d65c21263cf5b0f4a70c230a77b26bc.tar.gz#/%{name}-%{version}.tar.gz
Patch0:         0001-propagate-test-process-exit-status.patch
Patch1:         0002-wait-for-qmi-service.patch
ExclusiveArch:  aarch64
BuildRequires:  gcc meson ninja-build
BuildRequires:  glib2-devel pkgconfig(libprotobuf-c) /usr/bin/protoc /usr/bin/protoc-c
BuildRequires:  libqmi-devel
BuildRequires:  python3-devel vala
Requires:       glib2 protobuf-c libqmi

%description
Userspace library to expose Qualcomm Sensor Core (SSC) sensors via QMI.
Provides the ssccli command-line tool for interacting with SSC sensors.

%package devel
Summary:        Development files for libssc
Requires:       %{name}%{?_isa} = %{version}-%{release}

%description devel
Headers, pkg-config data and Vala bindings for building against libssc.

%prep
%autosetup -p1 -n libssc

%build
%meson
%meson_build

%install
%meson_install

%files
%license LICENSE
%{_bindir}/ssccli
%{_libdir}/libssc.so.2*
%exclude %{_libexecdir}/installed-tests
%exclude %{python3_sitelib}/ssc_server
%exclude %{_datadir}/gir-1.0/SSC-2.gir
%exclude %{_libdir}/girepository-1.0/SSC-2.typelib

%files devel
%{_libdir}/libssc.so
%{_includedir}/libssc
%{_libdir}/pkgconfig/libssc.pc
%{_datadir}/vala/vapi/libssc.vapi
%{_datadir}/vala/vapi/libssc.deps

%changelog
* Fri Dec 11 2026 GhfunNiHe <131235947+GhfunNiHe@users.noreply.github.com> - 0.4.4-2
- Package libssc separately from iio-sensor-proxy-ssc
- Retry the QRTR SSC service lookup during cold start
- Carry the upstream test-wrapper exit-status fix

* Sat Oct 17 2026 Sheng Packaging <packaging@sheng.local> - 0.4.4-2
- License: GPLv3 -> GPL-3.0-or-later: upstream LICENSE is the GPL-3 text and
  the source headers grant "or any later version" (legacy GPLv3 means "only")
- Ship the upstream license text (%license LICENSE)

* Mon Oct 12 2026 Sheng Packaging <packaging@sheng.local> - 0.4.4-1
- Package Vala VAPI bindings; add vala BuildRequires so the package builds
  deterministically regardless of whether vala is present in the build env