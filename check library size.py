import pkg_resources
import os

def get_package_sizes():
    installed_packages = pkg_resources.working_set
    for package in installed_packages:
        package_path = package.location  # Get the installation path
        size = sum(os.path.getsize(os.path.join(package_path, f)) for f in os.listdir(package_path) if os.path.isfile(os.path.join(package_path, f)))
        print(f'{package.key}=={package.version}, Size: {size / (1024 ** 2):.2f} MB')

get_package_sizes()
