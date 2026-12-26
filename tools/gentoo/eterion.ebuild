# Distributed under the terms of the GNU General Public License v2

EAPI=8

PYTHON_COMPAT=( python3_{12..14} )

inherit desktop optfeature python-single-r1 xdg

DESCRIPTION="APRS: station map, messages and frame monitor, over Direwolf or APRS-IS (in Polish)"
HOMEPAGE="https://www.direwolf.org/"
SRC_URI="${P}.tar.xz"

LICENSE="GPL-2+ BSD BSD-2 MIT CC-BY-SA-2.0 OFL-1.1 ODbL-1.0"
SLOT="0"
KEYWORDS="amd64 arm64 x86"
IUSE="+direwolf +gui +sound"
REQUIRED_USE="${PYTHON_REQUIRED_USE}"
RESTRICT="fetch"

RDEPEND="
	${PYTHON_DEPS}
	direwolf? ( media-radio/direwolf )
	gui? (
		$(python_gen_cond_dep '
			dev-python/pygobject:3[${PYTHON_USEDEP}]
		')
		net-libs/webkit-gtk:4.1[introspection]
		x11-libs/gtk+:3[introspection]
	)
	sound? ( media-libs/libpulse )
"
BDEPEND="${PYTHON_DEPS}"

pkg_nofetch() {
	einfo "Skopiuj ${A} do katalogu DISTDIR (robi to instaluj.sh)."
}

src_compile() { :; }

src_install() {
	insinto /usr/share/${PN}
	doins -r eterion
	fperms 0755 /usr/share/${PN}/eterion/askpass.sh
	python_optimize "${ED}/usr/share/${PN}"

	cat > "${T}/${PN}" <<-EOF || die
		#!/bin/sh
		PYTHONPATH="${EPREFIX}/usr/share/${PN}" exec "${PYTHON}" -m eterion "\$@"
	EOF
	dobin "${T}/${PN}"

	insinto /usr/share/icons/hicolor/scalable/apps
	newins eterion/static/icon.svg ${PN}.svg
	make_desktop_entry --eapi9 ${PN} -n "Eterion APRS" -i ${PN} -c "Network;HamRadio" -e "StartupWMClass=eterion"
	dodoc README.md
}

pkg_postinst() {
	xdg_pkg_postinst
	optfeature "ikona przy zegarze w GNOME" dev-libs/libayatana-appindicator
	optfeature "tryb interfejs, czyli sterowanie programem na innym komputerze" net-misc/openssh
	optfeature "dźwięki bez PulseAudio i PipeWire" media-sound/alsa-utils
}
