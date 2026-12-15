#!/bin/sh
# Build the rule register's page for a project, or for these tools. Needs sphinx-needs, pinned because its releases
# change output: pip install sphinx-needs==9.4.0.
#
#   tools/register/build.sh [PROJECT]   # PROJECT: a project's root; default: these tools
#
# Writes PROJECT/.register/ (keep it out of git): the shared settings (base.toml), needs.json for agents and the page,
# built into PROJECT/.register/_build. The project's own settings are PROJECT/ubproject.toml, which extends the
# shared ones; without it the shared settings are used as they are. The build fails, naming each one, where a rule
# that says it is checked has no check, a requirement has no test, or a link names nothing.
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "${1:-$here/../..}" && pwd) || exit 2
dir="$root/.register"
mkdir -p "$dir" && cp "$here/base.toml" "$dir/base.toml" || exit 2
python3 "$here/register.py" "$root" --out-dir "$dir" || exit 2
settings="$root/ubproject.toml"
[ -f "$settings" ] || settings="$dir/base.toml"
cat > "$dir/conf.py" <<CONF
project = 'Rule register'
extensions = ['sphinx_needs']
needs_from_toml = '$settings'
exclude_patterns = ['_build']
html_title = 'Rules and what holds them'
CONF
${SPHINX_BUILD:-sphinx-build} -q -W --keep-going -b html "$dir" "$dir/_build"
status=$?
echo "Page: $dir/_build/index.html   For agents: $dir/_build/needs.json"
exit $status
