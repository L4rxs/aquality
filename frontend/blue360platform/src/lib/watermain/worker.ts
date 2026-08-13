import { Workspace, Project, LinkProperty, readBinary } from "epanet-js";

self.onmessage = (event) => {
  const { pipeId, inpContent } = event.data;

  try {
    const ws = new Workspace();
    const model = new Project(ws);

    // Escribir archivo INP en el workspace virtual WASM
    ws.writeFile("cerete_temp.inp", inpContent);

    // Abrir el proyecto
    model.open("cerete_temp.inp", "report.rpt", "out.bin");

    // 1. Obtener resultados basales de presión corriendo sin modificaciones
    model.solveH();
    model.saveH();
    
    // Leer el binario de resultados basal
    const baseBin = ws.readFile("out.bin", "binary");
    const baseResults = readBinary(baseBin);

    // 2. Aplicar el cierre virtual de la tubería
    const linkIndex = model.getLinkIndex(pipeId);
    model.setLinkValue(linkIndex, LinkProperty.InitStatus, 0); // 0 = Cerrado

    // Re-correr simulación hidráulica
    model.solveH();
    model.saveH();
    model.close();

    // Leer el binario de resultados modificados
    const postBin = ws.readFile("out.bin", "binary");
    const postResults = readBinary(postBin);

    self.postMessage({
      status: "success",
      data: { base: baseResults, post: postResults },
    });
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  } catch (error: any) {
    self.postMessage({
      status: "error",
      error: error.message,
    });
  }
};
