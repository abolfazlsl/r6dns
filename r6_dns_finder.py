"""Entry point for R6 DNS Finder GUI."""

from r6_dns.gui import R6DnsFinderApp
from r6_dns.utils import is_windows, request_admin_elevation


def main():
    if not is_windows():
        print("This tool is intended for Windows 10/11.")
        return
    request_admin_elevation()
    app = R6DnsFinderApp()
    app.mainloop()


if __name__ == "__main__":
    main()
