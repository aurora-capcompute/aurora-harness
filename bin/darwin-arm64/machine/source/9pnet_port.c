// SPDX-License-Identifier: GPL-2.0
/*
 * 9P over a virtio serial port, for the guest of Aurora's workspace machine.
 *
 * Linux's 9P client speaks to a file server over a socket, or over virtio when
 * the server is QEMU itself. Aurora's server is a program outside QEMU, at the
 * other end of a serial port. Carrying the bytes in a process of the guest's
 * costs each message several switches, which an emulated processor makes dear:
 * this takes them straight between the client and the port's two queues.
 *
 * aurora-guest hands it one virtio-serial device (max_ports=2, so one port)
 * by taking the device from virtio_console. It serves one mount, for the
 * machine's life.
 */
#include <linux/fs_context.h>
#include <linux/module.h>
#include <linux/scatterlist.h>
#include <linux/slab.h>
#include <linux/unaligned.h>
#include <linux/virtio.h>
#include <linux/virtio_config.h>
#include <linux/virtio_console.h>
#include <net/9p/9p.h>
#include <net/9p/client.h>
#include <net/9p/transport.h>

#define HEADER 7 /* size[4] type[1] tag[2] */
#define PAGES 32
#define PORT 1 /* port 0 is kept for a console */

/* The device's queues: port 0's two, the control ones, then port 1's. */
enum { CONTROL_OUT = 3, RX = 4, TX = 5, QUEUES = 6 };

static struct port {
	struct virtio_device *vdev;
	struct virtqueue *rx, *tx;
	struct p9_client *client;
	struct virtio_console_control hello[3];
	spinlock_t lock; /* tx */
	wait_queue_head_t space;
	/* The reply being received. */
	u8 header[HEADER];
	u32 got, size;
	struct p9_req_t *req;
	unsigned int owed; /* pages given back since the device was told */
} *port;

static DEFINE_MUTEX(port_lock); /* port, and its client */

/* begin finds whose reply a whole header announces. */
static bool begin(struct port *p)
{
	struct p9_req_t *req;

	p->size = get_unaligned_le32(p->header);
	req = p9_tag_lookup(p->client, get_unaligned_le16(p->header + 5));
	if (!req)
		return false;
	if (p->size < HEADER || p->size > req->rc.capacity || !req->rc.sdata ||
	    READ_ONCE(req->status) != REQ_STATUS_SENT) {
		p9_req_put(p->client, req);
		return false;
	}
	memcpy(req->rc.sdata, p->header, HEADER);
	p->req = req;
	return true;
}

static void receive(struct port *p, const u8 *data, u32 len)
{
	while (len && p->client && p->client->status != Disconnected) {
		u32 n;

		if (p->got < HEADER) {
			n = min(len, HEADER - p->got);
			memcpy(p->header + p->got, data, n);
			if (p->got + n == HEADER && !begin(p)) {
				dev_err(&p->vdev->dev, "9p: a reply to nothing\n");
				p->client->status = Disconnected;
				return;
			}
		} else {
			n = min(len, p->size - p->got);
			memcpy(p->req->rc.sdata + p->got, data, n);
		}
		p->got += n;
		data += n;
		len -= n;
		if (p->req && p->got == p->size) {
			p->req->rc.size = p->size;
			p9_client_cb(p->client, p->req, REQ_STATUS_RCVD);
			p->req = NULL;
			p->got = 0;
		}
	}
}

static int give(struct port *p, void *page)
{
	struct scatterlist sg;

	sg_init_one(&sg, page, PAGE_SIZE);
	return virtqueue_add_inbuf(p->rx, &sg, 1, page, GFP_ATOMIC);
}

static void rx_done(struct virtqueue *vq)
{
	struct port *p = vq->vdev->priv;
	unsigned int len;
	void *page;

	do {
		virtqueue_disable_cb(vq);
		while ((page = virtqueue_get_buf(vq, &len))) {
			receive(p, page, min_t(unsigned int, len, PAGE_SIZE));
			if (!give(p, page))
				p->owed++;
		}
	} while (!virtqueue_enable_cb(vq));
	/*
	 * The device sees pages given back by itself, unless it found none at
	 * all: it then waits to be told, and all of them come back here.
	 */
	if (p->owed >= PAGES / 2) {
		p->owed = 0;
		virtqueue_kick(vq);
	}
}

static void tx_done(struct virtqueue *vq)
{
	struct port *p = vq->vdev->priv;

	virtqueue_disable_cb(vq);
	wake_up(&p->space);
}

/*
 * room frees the requests the device has taken and says whether there is room
 * for one more. The device interrupts for them only while somebody waits.
 */
static bool room(struct port *p)
{
	struct p9_req_t *req;
	unsigned int len;

	do {
		virtqueue_disable_cb(p->tx);
		while ((req = virtqueue_get_buf(p->tx, &len)))
			p9_req_put(p->client, req);
	} while (!p->tx->num_free && !virtqueue_enable_cb(p->tx));
	return p->tx->num_free;
}

static bool room_locked(struct port *p)
{
	unsigned long flags;
	bool ok;

	spin_lock_irqsave(&p->lock, flags);
	ok = room(p);
	spin_unlock_irqrestore(&p->lock, flags);
	return ok;
}

static int port_request(struct p9_client *client, struct p9_req_t *req)
{
	struct port *p = client->trans;
	struct scatterlist sg;
	unsigned long flags;
	int err;

	sg_init_one(&sg, req->tc.sdata, req->tc.size);
	spin_lock_irqsave(&p->lock, flags);
	while (!room(p)) {
		spin_unlock_irqrestore(&p->lock, flags);
		err = wait_event_killable(p->space, room_locked(p));
		if (err)
			return err;
		spin_lock_irqsave(&p->lock, flags);
	}
	WRITE_ONCE(req->status, REQ_STATUS_SENT);
	/* The queue holds the request's second reference until room. */
	err = virtqueue_add_outbuf(p->tx, &sg, 1, req, GFP_ATOMIC);
	if (!err)
		virtqueue_kick(p->tx);
	spin_unlock_irqrestore(&p->lock, flags);
	return err ? -EIO : 0;
}

/* A request is sent at once: a flush follows it, and a reply still comes. */
static int port_cancel(struct p9_client *client, struct p9_req_t *req)
{
	return 1;
}

static int port_create(struct p9_client *client, struct fs_context *context)
{
	int err = -ENODEV;

	mutex_lock(&port_lock);
	if (port && !port->client) {
		client->trans = port;
		client->status = Connected;
		port->client = client;
		err = 0;
	}
	mutex_unlock(&port_lock);
	return err;
}

/*
 * One mount for the machine's life: the device stops with it, holding nothing
 * of the client's, and serves no other.
 */
static void port_close(struct p9_client *client)
{
	struct port *p = client->trans;
	struct p9_req_t *req;

	client->status = Disconnected;
	if (!p)
		return;
	virtio_reset_device(p->vdev);
	mutex_lock(&port_lock);
	port = NULL;
	mutex_unlock(&port_lock);
	room_locked(p);
	while ((req = virtqueue_detach_unused_buf(p->tx)))
		p9_req_put(client, req);
	if (p->req)
		p9_req_put(client, p->req);
	client->trans = NULL;
}

static struct p9_trans_module port_trans = {
	.name = "port",
	.maxsize = 256 * 1024,
	.create = port_create,
	.close = port_close,
	.request = port_request,
	.cancel = port_cancel,
	.owner = THIS_MODULE,
};

static int hello(struct port *p, struct virtqueue *control)
{
	static const u16 say[][3] = {
		{ VIRTIO_CONSOLE_DEVICE_READY, 0, 1 },
		{ VIRTIO_CONSOLE_PORT_READY, PORT, 1 },
		{ VIRTIO_CONSOLE_PORT_OPEN, PORT, 1 },
	};
	struct scatterlist sg;
	int i, err;

	for (i = 0; i < ARRAY_SIZE(say); i++) {
		p->hello[i].event = cpu_to_virtio16(p->vdev, say[i][0]);
		p->hello[i].id = cpu_to_virtio32(p->vdev, say[i][1]);
		p->hello[i].value = cpu_to_virtio16(p->vdev, say[i][2]);
		sg_init_one(&sg, &p->hello[i], sizeof(p->hello[i]));
		err = virtqueue_add_outbuf(control, &sg, 1, &p->hello[i], GFP_KERNEL);
		if (err)
			return err;
	}
	virtqueue_kick(control);
	return 0;
}

static int port_probe(struct virtio_device *vdev)
{
	struct virtqueue_info info[QUEUES] = {
		/* Unused, but a queue without a name would shift the others. */
		{ "console-rx", NULL }, { "console-tx", NULL }, { "control-in", NULL },
		[CONTROL_OUT] = { "control", NULL },
		[RX] = { "rx", rx_done },
		[TX] = { "tx", tx_done },
	};
	struct virtqueue *vqs[QUEUES];
	struct port *p;
	int i, err;

	if (port || !virtio_has_feature(vdev, VIRTIO_CONSOLE_F_MULTIPORT))
		return -ENODEV;
	p = kzalloc(sizeof(*p), GFP_KERNEL);
	if (!p)
		return -ENOMEM;
	p->vdev = vdev;
	vdev->priv = p;
	spin_lock_init(&p->lock);
	init_waitqueue_head(&p->space);
	err = virtio_find_vqs(vdev, QUEUES, vqs, info, NULL);
	if (err)
		goto free;
	p->rx = vqs[RX];
	p->tx = vqs[TX];
	virtqueue_disable_cb(p->tx);
	virtio_device_ready(vdev);
	for (i = 0; i < PAGES; i++) {
		void *page = (void *)__get_free_page(GFP_KERNEL);

		err = page ? give(p, page) : -ENOMEM;
		if (err)
			goto reset;
	}
	virtqueue_kick(p->rx);
	err = hello(p, vqs[CONTROL_OUT]);
	if (err)
		goto reset;
	mutex_lock(&port_lock);
	port = p;
	mutex_unlock(&port_lock);
	return 0;
reset:
	/* The machine does not start: its few pages end with it. */
	virtio_reset_device(vdev);
	vdev->config->del_vqs(vdev);
free:
	kfree(p);
	return err;
}

static const struct virtio_device_id ids[] = {
	{ VIRTIO_ID_CONSOLE, VIRTIO_DEV_ANY_ID },
	{ 0 },
};

static const unsigned int features[] = { VIRTIO_CONSOLE_F_MULTIPORT };

static struct virtio_driver port_driver = {
	.driver = { .name = "9pnet_port", .suppress_bind_attrs = true },
	.id_table = ids,
	.feature_table = features,
	.feature_table_size = ARRAY_SIZE(features),
	.probe = port_probe,
};

/* There is no exit: once loaded it stays. */
static int __init port_init(void)
{
	int err = register_virtio_driver(&port_driver);

	if (!err)
		v9fs_register_trans(&port_trans);
	return err;
}
module_init(port_init);

MODULE_DESCRIPTION("9P over a virtio serial port, for Aurora's workspace machine");
MODULE_LICENSE("GPL");
