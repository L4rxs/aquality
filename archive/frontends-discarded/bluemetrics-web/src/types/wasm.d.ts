/**
 * Type definitions for epanet-js
 * (Until official @types/epanet-js is available)
 */

declare module 'epanet-js' {
  export class Workspace {
    writeFile(filename: string, content: string): void;
    readFile(filename: string): string;
    deleteFile(filename: string): void;
  }

  export class Project {
    open(inputFile: string, reportFile: string, outputFile: string): void;
    close(): void;

    solveH(): void;
    clearReport(): void;

    getCount(countType: 'NODE' | 'LINK'): number;

    getNodeId(index: number): string;
    getNodeIndex(id: string): number;
    getNodeType(index: number): number;
    getNodeValue(index: number, property: string): number;
    setNodeValue(index: number, property: string, value: number): void;
    getLinkNodes(index: number): [number, number];

    getLinkId(index: number): string;
    getLinkIndex(id: string): number;
    getLinkType(index: number): number;
    getLinkValue(index: number, property: string): number;
    setLinkValue(index: number, property: string, value: number): void;
  }
}
