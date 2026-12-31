from pathlib import Path

import setuptools

long_description = Path(__file__).with_name("README_pypi.md").read_text(encoding="utf-8")

setuptools.setup(
    name="pydraw",
    version="3.0.post1",
    author="Noah Coetsee",
    author_email="noah@noahcoetsee.me",
    description="A Python graphics library for drawing, animation and interactive games",
    long_description=long_description,
    long_description_content_type="text/markdown",
    url="https://pydraw.dev/",
    project_urls={
        "Documentation": "https://pydraw.dev/docs",
        "Playground": "https://pydraw.dev/play",
        "Source": "https://github.com/pydraw/pydraw",
    },
    packages=setuptools.find_packages(exclude=("tests", "tests.*")),
    classifiers=[
        "Programming Language :: Python :: 3",
        "License :: OSI Approved :: MIT License",
        "Operating System :: OS Independent",
    ],
    license='MIT',
    install_requires=[
        'pillow',
        # 'PyObjC',
        # 'pygobject',
    ],
    python_requires='>=3.8',
)
