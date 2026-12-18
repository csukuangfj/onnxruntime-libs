from pathlib import Path
import glob
import re

path = Path("tools/ci_build/build.py")
content = path.read_text()
marker = "    if args.clean:\n"
replacement = r'''// Apple's libc++ only provides floating-point to_chars from macOS 13.3
#if defined(__APPLE__) && defined(__ENVIRONMENT_MAC_OS_X_VERSION_MIN_REQUIRED__) && \
    __ENVIRONMENT_MAC_OS_X_VERSION_MIN_REQUIRED__ < 130300
constexpr bool kHasFloatingPointToChars = false;
#else
constexpr bool kHasFloatingPointToChars = true;
#endif

template <typename T>
void PrintNumber(std::ostream& os, T value) {
  if constexpr (std::is_floating_point_v<T>) {
    if (std::isnan(value)) {
      os << (std::signbit(value) ? "-nan" : "nan");
      return;
    }
  }
  if constexpr (std::is_floating_point_v<T> && !kHasFloatingPointToChars) {
    std::ostringstream stream;
    stream.imbue(std::locale::classic());
    stream << std::setprecision(std::numeric_limits<T>::max_digits10) << value;
    os << stream.str();
  } else {
    std::array<char, 32> buf{};
    const auto res = std::to_chars(buf.data(), buf.data() + buf.size(), value);
    os.write(buf.data(), res.ptr - buf.data());
  }
}'''
patch = r'''    if args.build:
        import glob
        import re
        from pathlib import Path
        pattern = re.compile(
            r"// Format numbers with std\.to_chars: locale-independent and, for floating\n"
            r"// point, the shortest form that round-trips through the parser\.\n"
            r"template <typename T>\nvoid PrintNumber\(std::ostream& os, T value\) \{.*\n\}\n\n(?=bool )",
            re.DOTALL,
        )
        for printer in glob.glob(os.path.join(build_dir, "**", "_deps/onnx-src/onnx/defs/printer.cc"), recursive=True):
            source = Path(printer).read_text()
            for include in ("#include <limits>\\n", "#include <locale>\\n", "#include <sstream>\\n"):
                if include not in source:
                    source = source.replace("#include <iomanip>\\n", "#include <iomanip>\\n" + include, 1)
            source, count = pattern.subn(lambda match: REPLACEMENT + "\n\n", source, count=1)
            if count != 1:
                raise SystemExit(f"could not patch fetched ONNX printer: {printer}")
            Path(printer).write_text(source)
            print(f"Patched fetched ONNX printer: {printer}")

'''.replace('REPLACEMENT', repr(replacement))
if marker not in content:
    raise SystemExit("build.py insertion point not found")
path.write_text(content.replace(marker, patch + marker, 1))
