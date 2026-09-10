# Distributing Psensor2

Every channel below starts from the same source tree. Cut a release first:

    git tag -a v2.0.0 -m "Psensor2 2.0.0"
    git push --tags

The GitHub Actions workflow (`.github/workflows/build.yml`) builds `.deb`
packages for Ubuntu 24.04, 22.04 and Debian bookworm on every push, and
attaches them to the GitHub release when a `v*` tag is pushed. Users can
then `sudo apt install ./psensor2_*.deb`.

## Launchpad PPA (`apt install psensor2` on Ubuntu)

One-time setup: create a Launchpad account, upload a GPG key to it and sign
the code of conduct. Then `sudo apt install devscripts dput debhelper`.

For each Ubuntu series you want to support (noble, jammy, ...):

    # from the source tree, on a clean checkout of the tag
    make dist                                  # -> psensor2-2.0.0.tar.gz
    mv psensor2-2.0.0.tar.gz ../psensor2_2.0.0.orig.tar.gz
    dch --distribution noble --newversion 2.0.0-1~noble1 "PPA build for noble"
    debuild -S -sa                             # signed source package
    dput ppa:<launchpad-user>/psensor2 ../psensor2_2.0.0-1~noble1_source.changes

Launchpad builds the binaries. Users install with:

    sudo add-apt-repository ppa:<launchpad-user>/psensor2
    sudo apt install psensor2

## Flathub (GNOME Software / KDE Discover on every distro)

The manifest is `packaging/io.github.jeremy_rutman.psensor2.yml`. Test locally:

    flatpak install flathub org.gnome.Sdk//47 org.gnome.Platform//47
    flatpak-builder --user --install --force-clean build-dir packaging/io.github.jeremy_rutman.psensor2.yml
    flatpak run io.github.jeremy_rutman.psensor2

Then fork https://github.com/flathub/flathub,
add the manifest in a branch named after the app id, and open a pull request;
Flathub's bot builds it and reviewers check the metainfo and permissions.

The app id `io.github.jeremy_rutman.psensor2` must match the GitHub account
that hosts the repo; it is defined once in `configure.ac`, in the metainfo
file name and content, and in the manifest.

## openSUSE Build Service (deb + rpm for many distros at once)

Create a project on https://build.opensuse.org, add the `debian/` directory
and the `.orig.tar.gz` as sources, and enable Ubuntu, Debian, Fedora and
openSUSE targets. OBS publishes a repository per target.

## Arch Linux (AUR)

A `PKGBUILD` needs only the tarball URL, `depends=(gtk3 lm_sensors libgtop
libnotify libayatana-appindicator udisks2 json-c curl)` and the autotools
`./configure && make && make install` steps.

## Debian / Ubuntu official archives

File an ITP bug against `wnpp`, find a sponsor on debian-mentors, and upload
to unstable; Ubuntu syncs from Debian. Expect to be asked why the fork is
not merged into psensor: the upstream project has been inactive since 2016
and its homepage is gone, which is the answer.
