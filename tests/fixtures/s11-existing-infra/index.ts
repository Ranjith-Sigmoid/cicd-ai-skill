import Fastify from "fastify";
const app = Fastify();
app.listen({ port: Number(process.env.PORT) || 8080, host: "0.0.0.0" });
