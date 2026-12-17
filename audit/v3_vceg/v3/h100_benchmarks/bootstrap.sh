# Ubuntu's system Python has venv but may lack the optional ensurepip package.
project_venv() {
  local target="$1"
  local wheel="$PWD/data/wheels/pip-25.3-py3-none-any.whl"
  if [[ -x "$target/bin/python" ]] && "$target/bin/python" -IB -c 'import pip; assert pip.__version__=="25.3"' 2>/dev/null; then
    return
  fi
  test -r "$wheel"
  /usr/bin/python3 -m venv --without-pip "$target"
  PYTHONPATH="$wheel" "$target/bin/python" -B -m pip --isolated install --no-index --no-deps --no-cache-dir --ignore-installed "$wheel"
}
