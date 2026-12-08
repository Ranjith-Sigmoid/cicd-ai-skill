const express = require('express'); const { Kafka } = require('kafkajs');
const kafka = new Kafka({ brokers: [process.env.KAFKA_BROKERS] });
const app = express(); app.listen(process.env.PORT || 8081);
const consumer = kafka.consumer({ groupId: 'orders' }); consumer.run({ eachMessage: async () => {} });
