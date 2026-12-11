"""
import dataclasses

from waitress import serve

from eam.app import create_app
from eam.config import load
from eam.container import build_services
from eam.logger import log
from eam.repositories.memory_repos import MemoryRepos


def main():
    repos = MemoryRepos()
    services.worker.start()
    serve(create_app(services, log=log), host='0.0.0.0', port=config.port, threads=8)


if __name__ == '__main__':
    main()
