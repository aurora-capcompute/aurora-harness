# QEMU's devices for Aurora's machine: ARM's virtual board, PCI, and the
# virtio devices launch.go names. Nothing else is compiled in.
CONFIG_ARM_VIRT=y
CONFIG_VIRTIO_PCI=y
CONFIG_VIRTIO_BLK=y
CONFIG_VIRTIO_SERIAL=y
CONFIG_VIRTIO_RNG=y
